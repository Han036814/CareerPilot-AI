"""WeChat Open Platform + QQ Connect OAuth, with local demo bypass when unset."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenResponse
from app.services.auth_service import AuthService

DEMO_CODE = "demo"


class OAuthService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = UserRepository(db)
        self.auth = AuthService(db)

    def providers_status(self) -> dict[str, Any]:
        wechat_real = settings.wechat_oauth_configured
        qq_real = settings.qq_oauth_configured
        demo = settings.oauth_demo_mode
        return {
            "wechat": {
                "configured": settings.wechat_login_available,
                "demo": demo and not wechat_real,
                "label": "微信",
                "message": (
                    "已配置微信开放平台，可扫码/授权登录"
                    if wechat_real
                    else (
                        "演示模式：点击后以演示账号登录（未配置真实微信 AppID）"
                        if demo
                        else "未配置 WECHAT_APP_ID / WECHAT_APP_SECRET"
                    )
                ),
            },
            "qq": {
                "configured": settings.qq_login_available,
                "demo": demo and not qq_real,
                "label": "QQ",
                "message": (
                    "已配置 QQ 互联，可授权登录"
                    if qq_real
                    else (
                        "演示模式：点击后以演示账号登录（未配置真实 QQ AppID）"
                        if demo
                        else "未配置 QQ_APP_ID / QQ_APP_KEY"
                    )
                ),
            },
            "qq_email": {
                "configured": True,
                "label": "QQ 邮箱",
                "message": "支持使用 @qq.com / @foxmail.com 邮箱账号密码登录（需先注册）",
            },
            "frontend_callback": settings.oauth_frontend_callback,
            "demo_mode": demo,
            "demo_email": settings.oauth_demo_email if demo else None,
        }

    def build_authorize_url(self, provider: str, *, remember: bool = True) -> str:
        provider = provider.lower().strip()
        state = self._sign_state(provider=provider, remember=remember)

        if provider == "wechat":
            if settings.wechat_oauth_configured:
                query = urlencode(
                    {
                        "appid": settings.wechat_app_id.strip(),
                        "redirect_uri": settings.wechat_redirect_uri.strip(),
                        "response_type": "code",
                        "scope": "snsapi_login",
                        "state": state,
                    }
                )
                return f"https://open.weixin.qq.com/connect/qrconnect?{query}#wechat_redirect"
            if settings.oauth_demo_mode:
                return self._demo_callback_url("wechat", state)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="微信登录未配置：请在 backend/.env 填写 WECHAT_APP_ID 与 WECHAT_APP_SECRET",
            )

        if provider == "qq":
            if settings.qq_oauth_configured:
                query = urlencode(
                    {
                        "client_id": settings.qq_app_id.strip(),
                        "redirect_uri": settings.qq_redirect_uri.strip(),
                        "response_type": "code",
                        "scope": "get_user_info",
                        "state": state,
                    }
                )
                return f"https://graph.qq.com/oauth2.0/authorize?{query}"
            if settings.oauth_demo_mode:
                return self._demo_callback_url("qq", state)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="QQ 登录未配置：请在 backend/.env 填写 QQ_APP_ID 与 QQ_APP_KEY",
            )

        raise HTTPException(status_code=400, detail="不支持的登录方式")

    def _demo_callback_url(self, provider: str, state: str) -> str:
        base = (
            settings.wechat_redirect_uri
            if provider == "wechat"
            else settings.qq_redirect_uri
        )
        # Point start → our own callback with demo code (no external IdP).
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}{urlencode({'code': DEMO_CODE, 'state': state})}"

    def handle_callback(self, provider: str, *, code: str, state: str) -> tuple[TokenResponse, bool]:
        provider = provider.lower().strip()
        meta = self._verify_state(state, expected_provider=provider)
        remember = bool(meta.get("remember", True))
        if not code:
            raise HTTPException(status_code=400, detail="缺少授权 code")

        if code == DEMO_CODE and settings.oauth_demo_mode:
            user = self._ensure_demo_user(provider)
            return self.auth._token_response(user), remember

        if provider == "wechat":
            profile = self._exchange_wechat(code)
        elif provider == "qq":
            profile = self._exchange_qq(code)
        else:
            raise HTTPException(status_code=400, detail="不支持的登录方式")

        user = self.repo.get_by_oauth(provider, profile["openid"])
        if user is None:
            email = profile.get("email") or f"{provider}_{profile['openid'][:40]}@oauth.careerpilot.local"
            base = email
            n = 0
            while self.repo.get_by_email(email):
                n += 1
                email = f"{base.split('@')[0]}_{n}@{base.split('@')[1]}"
            user = self.repo.create_user(
                email=email,
                password_hash=hash_password(secrets.token_urlsafe(32)),
                nickname=(profile.get("nickname") or f"{provider}用户")[:64],
                role="user",
                avatar_url=profile.get("avatar_url"),
                oauth_provider=provider,
                oauth_openid=profile["openid"],
                oauth_unionid=profile.get("unionid"),
            )
        else:
            if profile.get("nickname"):
                user.nickname = profile["nickname"][:64]
            if profile.get("avatar_url"):
                user.avatar_url = profile["avatar_url"]
            if profile.get("unionid"):
                user.oauth_unionid = profile["unionid"]
            self.repo.save(user)

        if not user.is_active:
            raise HTTPException(status_code=403, detail="账号已被禁用")
        return self.auth._token_response(user), remember

    def _ensure_demo_user(self, provider: str):
        email = settings.oauth_demo_email.strip().lower()
        user = self.repo.get_by_email(email)
        if user is None:
            user = self.repo.create_user(
                email=email,
                password_hash=hash_password("careerpilot"),
                nickname="张先生",
                role="user",
                oauth_provider=f"demo_{provider}",
                oauth_openid=f"demo_{provider}_openid",
            )
        if not user.is_active:
            raise HTTPException(status_code=403, detail="演示账号已被禁用")
        return user

    def _exchange_wechat(self, code: str) -> dict[str, Any]:
        if not settings.wechat_oauth_configured:
            raise HTTPException(status_code=400, detail="微信登录未配置")
        token_url = "https://api.weixin.qq.com/sns/oauth2/access_token"
        params = {
            "appid": settings.wechat_app_id.strip(),
            "secret": settings.wechat_app_secret.strip(),
            "code": code,
            "grant_type": "authorization_code",
        }
        with httpx.Client(timeout=20) as client:
            token_resp = client.get(token_url, params=params)
            token_data = token_resp.json()
            if token_data.get("errcode"):
                raise HTTPException(
                    status_code=400,
                    detail=f"微信授权失败：{token_data.get('errmsg') or token_data}",
                )
            access_token = token_data.get("access_token")
            openid = token_data.get("openid")
            if not access_token or not openid:
                raise HTTPException(status_code=400, detail="微信未返回 access_token/openid")

            user_resp = client.get(
                "https://api.weixin.qq.com/sns/userinfo",
                params={"access_token": access_token, "openid": openid},
            )
            user_data = user_resp.json()
            if user_data.get("errcode"):
                return {
                    "openid": openid,
                    "unionid": token_data.get("unionid"),
                    "nickname": "微信用户",
                    "avatar_url": None,
                }
            return {
                "openid": openid,
                "unionid": user_data.get("unionid") or token_data.get("unionid"),
                "nickname": user_data.get("nickname") or "微信用户",
                "avatar_url": user_data.get("headimgurl"),
            }

    def _exchange_qq(self, code: str) -> dict[str, Any]:
        if not settings.qq_oauth_configured:
            raise HTTPException(status_code=400, detail="QQ 登录未配置")
        with httpx.Client(timeout=20) as client:
            token_resp = client.get(
                "https://graph.qq.com/oauth2.0/token",
                params={
                    "grant_type": "authorization_code",
                    "client_id": settings.qq_app_id.strip(),
                    "client_secret": settings.qq_app_key.strip(),
                    "code": code,
                    "redirect_uri": settings.qq_redirect_uri.strip(),
                    "fmt": "json",
                },
            )
            token_data = token_resp.json()
            if token_data.get("error"):
                raise HTTPException(
                    status_code=400,
                    detail=f"QQ 授权失败：{token_data.get('error_description') or token_data}",
                )
            access_token = token_data.get("access_token")
            if not access_token:
                raise HTTPException(status_code=400, detail="QQ 未返回 access_token")

            me_resp = client.get(
                "https://graph.qq.com/oauth2.0/me",
                params={"access_token": access_token, "fmt": "json"},
            )
            me_data = me_resp.json()
            openid = me_data.get("openid")
            if not openid:
                raise HTTPException(status_code=400, detail="QQ 未返回 openid")

            info_resp = client.get(
                "https://graph.qq.com/user/get_user_info",
                params={
                    "access_token": access_token,
                    "oauth_consumer_key": settings.qq_app_id.strip(),
                    "openid": openid,
                },
            )
            info = info_resp.json()
            nickname = "QQ用户"
            avatar = None
            if int(info.get("ret", -1)) == 0:
                nickname = info.get("nickname") or nickname
                avatar = info.get("figureurl_qq_2") or info.get("figureurl_qq_1") or info.get("figureurl_2")
            return {
                "openid": openid,
                "unionid": None,
                "nickname": nickname,
                "avatar_url": avatar,
            }

    def _sign_state(self, *, provider: str, remember: bool) -> str:
        ts = str(int(time.time()))
        nonce = secrets.token_hex(8)
        rem = "1" if remember else "0"
        payload = f"{provider}.{ts}.{nonce}.{rem}"
        sig = hmac.new(
            settings.jwt_secret_key.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:32]
        return f"{payload}.{sig}"

    def _verify_state(self, state: str, *, expected_provider: str) -> dict[str, Any]:
        parts = (state or "").split(".")
        if len(parts) != 5:
            raise HTTPException(status_code=400, detail="无效的 OAuth state")
        provider, ts, nonce, rem, sig = parts
        payload = f"{provider}.{ts}.{nonce}.{rem}"
        expect = hmac.new(
            settings.jwt_secret_key.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:32]
        if not hmac.compare_digest(expect, sig):
            raise HTTPException(status_code=400, detail="OAuth state 校验失败")
        if provider != expected_provider:
            raise HTTPException(status_code=400, detail="OAuth provider 不匹配")
        try:
            age = int(time.time()) - int(ts)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="OAuth state 已损坏") from exc
        if age > 600:
            raise HTTPException(status_code=400, detail="授权已过期，请重试")
        return {"provider": provider, "remember": rem == "1", "nonce": nonce}
