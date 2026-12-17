# -*- coding: utf-8 -*-
"""素材库序列化与校验（独立于已下线的学员模块）。"""
from __future__ import annotations

from typing import Optional


def serialize_material_response(material, bound_students: Optional[list] = None) -> dict:
    """序列化素材响应。

    bound_students 参数保留为空占位，兼容历史调用方；学员绑定能力已下线。
    """
    return {
        "id": material.id,
        "filename": material.filename,
        "stored_name": material.stored_name,
        "file_size": material.file_size,
        "file_type": material.file_type,
        "category": material.category,
        "title": material.title,
        "description": material.description,
        "remark": material.remark,
        "tags": material.tags or [],
        "uploaded_by": material.uploaded_by,
        "download_count": material.download_count,
        "oss_key": material.oss_key,
        "source_material_id": material.source_material_id,
        "is_pre_masked": material.is_pre_masked,
        "folder_id": material.folder_id,
        "created_at": material.created_at,
    }


def ensure_material_not_bound(db, material_id: int) -> None:
    """学员绑定能力已下线，此处恒为通过。"""
    return None
