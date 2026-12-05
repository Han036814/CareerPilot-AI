from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai import ResumeAnalyzer
from app.core.database import get_db
from app.core.deps import get_current_user, require_ai_quota
from app.models.user import User
from app.schemas.common import ApiResponse, MessageResponse
from app.schemas.resume import (
    AIAnalyzeStatus,
    ResumeCreateManual,
    ResumeDetail,
    ResumeListItem,
    ResumeUpdateRequest,
    ResumeVersionDetail,
    ResumeVersionItem,
    RestoreVersionRequest,
    VersionCompareResult,
)
from app.services.resume_service import ResumeService


router = APIRouter()


@router.get("", response_model=ApiResponse[list[ResumeListItem]])
def list_resumes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).list_resumes(current_user)
    return ApiResponse(data=data)


@router.post("", response_model=ApiResponse[ResumeDetail])
def create_manual_resume(
    payload: ResumeCreateManual,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).create_manual(current_user, payload)
    return ApiResponse(data=data, message="简历已创建")


@router.post("/upload", response_model=ApiResponse[ResumeDetail])
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = await ResumeService(db).upload(current_user, file)
    message = "上传并解析成功" if data.parse_status == "parsed" else "上传完成，但解析失败"
    return ApiResponse(data=data, message=message)


@router.get("/ai/status", response_model=ApiResponse[AIAnalyzeStatus])
def ai_status(current_user: User = Depends(get_current_user)):
    _ = current_user
    return ApiResponse(data=AIAnalyzeStatus(**ResumeAnalyzer().status()))


@router.get("/{resume_id}", response_model=ApiResponse[ResumeDetail])
def get_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).get_detail(current_user, resume_id)
    return ApiResponse(data=data)


@router.put("/{resume_id}", response_model=ApiResponse[ResumeDetail])
def update_resume(
    resume_id: int,
    payload: ResumeUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).update(current_user, resume_id, payload)
    return ApiResponse(data=data, message="已保存并生成新版本")


@router.delete("/{resume_id}", response_model=ApiResponse[MessageResponse])
def delete_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ResumeService(db).delete(current_user, resume_id)
    return ApiResponse(data=MessageResponse(message="简历已删除"), message="简历已删除")


@router.get("/{resume_id}/download")
def download_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path, filename, media = ResumeService(db).download_path(current_user, resume_id)
    return FileResponse(path=path, filename=filename, media_type=media)


@router.get("/{resume_id}/versions", response_model=ApiResponse[list[ResumeVersionItem]])
def list_versions(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).list_versions(current_user, resume_id)
    return ApiResponse(data=data)


@router.get(
    "/{resume_id}/versions/compare",
    response_model=ApiResponse[VersionCompareResult],
)
def compare_versions(
    resume_id: int,
    left: int = Query(..., ge=1),
    right: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).compare_versions(current_user, resume_id, left, right)
    return ApiResponse(data=data)


@router.get(
    "/{resume_id}/versions/{version_number}",
    response_model=ApiResponse[ResumeVersionDetail],
)
def get_version(
    resume_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).get_version(current_user, resume_id, version_number)
    return ApiResponse(data=data)


@router.post(
    "/{resume_id}/versions/{version_number}/restore",
    response_model=ApiResponse[ResumeDetail],
)
def restore_version(
    resume_id: int,
    version_number: int,
    payload: RestoreVersionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = ResumeService(db).restore_version(
        current_user,
        resume_id,
        version_number,
        payload or RestoreVersionRequest(),
    )
    return ApiResponse(data=data, message="已恢复并生成新版本")


@router.post("/{resume_id}/analyze", response_model=ApiResponse[dict])
def analyze_resume(
    resume_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ai_quota),
):
    data = ResumeService(db).ai_analyze(current_user, resume_id)
    provider = str((data or {}).get("provider") or "")
    model = str((data or {}).get("model") or "")
    if provider == "rule-engine":
        message = "规则分析完成（非大模型）"
    else:
        message = f"大模型分析完成（{provider}/{model}）"
    return ApiResponse(data=data, message=message)
