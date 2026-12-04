from typing import List, Optional
from django.shortcuts import get_object_or_404
from django.db import IntegrityError, transaction
from ninja import NinjaAPI, Schema
from ninja.errors import HttpError
from users.models import User
from users.api import router as auth_router
from users.auth import jwt_auth
from users.permissions import require_roles, can_manage_course
from catalog.models import Course

api = NinjaAPI(title="Simple LMS API", version="1.0")
api.add_router("/auth/", auth_router)


class CourseIn(Schema):
    code: str
    title: str
    description: str = ""
    lecturer_id: int


class CourseUpdate(Schema):
    code: str
    title: str
    description: str = ""
    lecturer_id: int
    is_active: bool = True


class CoursePatch(Schema):
    code: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    lecturer_id: Optional[int] = None
    is_active: Optional[bool] = None


class CourseOut(Schema):
    id: int
    code: str
    title: str
    description: str
    lecturer_id: int
    is_active: bool


def to_course_out(course: Course) -> dict:
    return {
        "id": course.pk,
        "code": course.code,
        "title": course.title,
        "description": course.description,
        "lecturer_id": course.lecturer_id,
        "is_active": course.is_active,
    }


@api.get("/courses", response=List[CourseOut])
def list_courses(request, limit: int = 20, offset: int = 0):
    qs = Course.objects.all()[offset : offset + limit]
    return [to_course_out(c) for c in qs]


@api.get("/courses/{course_id}", response=CourseOut)
def get_course(request, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    return to_course_out(course)


@api.post("/courses", auth=jwt_auth, response={201: CourseOut})
def create_course(request, payload: CourseIn):
    require_roles(request.auth, "ADMIN", "LECTURER")
    if request.auth.role == "LECTURER":
        if payload.lecturer_id != request.auth.pk:
            raise HttpError(403, "Tidak boleh membuat Course untuk dosen lain")
    if not payload.code.strip() or not payload.title.strip():
        raise HttpError(400, "Kode dan judul wajib diisi")

    lecturer = User.objects.filter(
        id=payload.lecturer_id,
        role="LECTURER",
    ).first()
    if lecturer is None:
        raise HttpError(400, "Lecturer tidak ditemukan")

    try:
        with transaction.atomic():
            course = Course.objects.create(
                code=payload.code.strip(),
                title=payload.title.strip(),
                description=payload.description,
                lecturer=lecturer,
            )
    except IntegrityError:
        raise HttpError(400, "Kode Course sudah digunakan")

    return 201, to_course_out(course)


@api.put("/courses/{course_id}", auth=jwt_auth, response=CourseOut)
def update_course(request, course_id: int, payload: CourseUpdate):
    course = get_object_or_404(Course, pk=course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")

    if not payload.code.strip() or not payload.title.strip():
        raise HttpError(400, "Kode dan judul wajib diisi")

    if request.auth.role == "LECTURER":
        if payload.lecturer_id != request.auth.pk:
            raise HttpError(403, "Tidak boleh mengganti pemilik Course")

    lecturer = User.objects.filter(
        id=payload.lecturer_id,
        role="LECTURER",
    ).first()
    if lecturer is None:
        raise HttpError(400, "Lecturer tidak ditemukan")

    course.code = payload.code.strip()
    course.title = payload.title.strip()
    course.description = payload.description
    course.lecturer = lecturer
    course.is_active = payload.is_active

    try:
        with transaction.atomic():
            course.save()
    except IntegrityError:
        raise HttpError(400, "Kode Course sudah digunakan")

    return to_course_out(course)


@api.patch("/courses/{course_id}", auth=jwt_auth, response=CourseOut)
def patch_course(request, course_id: int, payload: CoursePatch):
    course = get_object_or_404(Course, pk=course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")

    data = payload.dict(exclude_unset=True)
    if not data:
        raise HttpError(400, "Tidak ada data yang diperbarui")
    if any(value is None for value in data.values()):
        raise HttpError(400, "Field tidak boleh null")

    if "code" in data:
        if not data["code"] or not data["code"].strip():
            raise HttpError(400, "Kode tidak boleh kosong")
        course.code = data["code"].strip()

    if "title" in data:
        if not data["title"] or not data["title"].strip():
            raise HttpError(400, "Judul tidak boleh kosong")
        course.title = data["title"].strip()

    if "description" in data:
        course.description = data["description"]

    if "is_active" in data:
        course.is_active = data["is_active"]

    if "lecturer_id" in data:
        if request.auth.role == "LECTURER":
            if data["lecturer_id"] != request.auth.pk:
                raise HttpError(403, "Tidak boleh mengganti pemilik Course")
        lecturer = User.objects.filter(
            id=data["lecturer_id"],
            role="LECTURER",
        ).first()
        if lecturer is None:
            raise HttpError(400, "Lecturer tidak ditemukan")
        course.lecturer = lecturer

    try:
        with transaction.atomic():
            course.save()
    except IntegrityError:
        raise HttpError(400, "Kode Course sudah digunakan")

    return to_course_out(course)


@api.delete("/courses/{course_id}", auth=jwt_auth, response={204: None})
def delete_course(request, course_id: int):
    course = get_object_or_404(Course, pk=course_id)
    if not can_manage_course(request.auth, course):
        raise HttpError(403, "Forbidden")
    course.delete()
    return 204, None
