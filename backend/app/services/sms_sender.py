from __future__ import annotations

import json
import logging
from typing import NoReturn

from alibabacloud_dypnsapi20170525 import models as dypns_models
from alibabacloud_dypnsapi20170525.client import Client as DypnsClient
from alibabacloud_tea_openapi import models as open_api_models
from fastapi import HTTPException, status
from Tea.exceptions import TeaException

from app.core.config import settings

logger = logging.getLogger(__name__)

_ENDPOINT = "dypnsapi.aliyuncs.com"
_ILLEGAL_MOBILE_CODES = frozenset(
    {"MOBILE_NUMBER_ILLEGAL", "ILLEGAL_MOBILE", "isv.MOBILE_NUMBER_ILLEGAL"}
)


def _raise_send_failure(err_code: str | None) -> NoReturn:
    if err_code in _ILLEGAL_MOBILE_CODES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="手机号格式不正确",
        )
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="短信发送失败，请稍后再试",
    )


def _build_client() -> DypnsClient:
    config = open_api_models.Config(
        access_key_id=settings.aliyun_sms_access_key_id.strip(),
        access_key_secret=settings.aliyun_sms_access_key_secret.strip(),
    )
    config.endpoint = _ENDPOINT
    return DypnsClient(config)


def send_verify_sms(phone: str, code: str) -> bool:
    """Send a 6-digit verify SMS via Aliyun DYPNS. Raises HTTPException on failure."""
    request = dypns_models.SendSmsVerifyCodeRequest(
        phone_number=phone,
        sign_name=settings.aliyun_sms_sign_name.strip(),
        template_code=settings.aliyun_sms_template_code.strip(),
        template_param=json.dumps({"code": code, "min": "5"}, ensure_ascii=False),
        valid_time=300,
    )
    try:
        response = _build_client().send_sms_verify_code(request)
        body = response.body if response is not None else None
        body_code = getattr(body, "code", None) if body is not None else None
        body_message = getattr(body, "message", None) if body is not None else None
        if body_code == "OK":
            return True
        logger.error(
            "Aliyun SMS send failed: phone=%s code=%s message=%s",
            phone,
            body_code,
            body_message,
        )
        _raise_send_failure(body_code)
    except HTTPException:
        raise
    except TeaException as exc:
        err_code = getattr(exc, "code", None) or ""
        logger.error(
            "Aliyun SMS TeaException: phone=%s code=%s message=%s raw=%s",
            phone,
            err_code,
            getattr(exc, "message", None),
            exc,
        )
        _raise_send_failure(err_code)
    except Exception as exc:
        logger.exception("Aliyun SMS unexpected error: phone=%s", phone)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="短信发送失败，请稍后再试",
        ) from exc
