from django.test import TestCase
from users.models import User
from catalog.models import Course
from users.security import create_access_token


class CourseAPITest(TestCase):
    def setUp(self):
        self.lecturer = User.objects.create_user(
            username="api_lecturer",
            password="test12345",
            role="LECTURER",
        )
        self.other_lecturer = User.objects.create_user(
            username="other_lecturer",
            password="test12345",
            role="LECTURER",
        )
        self.student = User.objects.create_user(
            username="api_student",
            password="test12345",
            role="STUDENT",
        )
        self.admin = User.objects.create_user(
            username="api_admin",
            password="test12345",
            role="ADMIN",
        )
        self.course = Course.objects.create(
            code="API_TEST",
            title="Course API Test",
            lecturer=self.lecturer,
        )
        # Membuat JWT untuk dosen pemilik Course
        self.token = create_access_token(self.lecturer)
        self.auth_header = f"Bearer {self.token}"

    def test_list_courses(self):
        response = self.client.get("/api/courses?limit=5")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any(row["code"] == "API_TEST" for row in response.json())
        )

    def test_detail_course(self):
        response = self.client.get(f"/api/courses/{self.course.id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "API_TEST")

    def test_course_not_found(self):
        response = self.client.get("/api/courses/99999999")
        self.assertEqual(response.status_code, 404)

    def test_put_course(self):
        response = self.client.put(
            f"/api/courses/{self.course.id}",
            data={
                "code": "API_UPDATED",
                "title": "Course Diperbarui",
                "lecturer_id": self.lecturer.id,
                "description": "Update dengan PUT",
                "is_active": True,
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=self.auth_header,
        )
        self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, "Course Diperbarui")

    def test_patch_course(self):
        response = self.client.patch(
            f"/api/courses/{self.course.id}",
            data={"title": "Judul Baru"},
            content_type="application/json",
            HTTP_AUTHORIZATION=self.auth_header,
        )
        self.assertEqual(response.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.title, "Judul Baru")
        self.assertEqual(self.course.code, "API_TEST")

    def test_delete_course(self):
        response = self.client.delete(
            f"/api/courses/{self.course.id}",
            HTTP_AUTHORIZATION=self.auth_header,
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Course.objects.filter(id=self.course.id).exists())

    # Skenario tambahan Modul 7 (halaman 14)
    def test_update_course_without_token(self):
        response = self.client.patch(
            f"/api/courses/{self.course.id}",
            data={"title": "Tanpa Token"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    def test_student_cannot_create_course(self):
        student_token = create_access_token(self.student)
        response = self.client.post(
            "/api/courses",
            data={
                "code": "STU01",
                "title": "Course Mahasiswa",
                "lecturer_id": self.lecturer.id,
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {student_token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_lecturer_cannot_update_other_lecturer_course(self):
        other_token = create_access_token(self.other_lecturer)
        response = self.client.patch(
            f"/api/courses/{self.course.id}",
            data={"title": "Diubah Dosen Lain"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {other_token}",
        )
        self.assertEqual(response.status_code, 403)

    def test_lecturer_cannot_transfer_course_ownership(self):
        response = self.client.patch(
            f"/api/courses/{self.course.id}",
            data={"lecturer_id": self.other_lecturer.id},
            content_type="application/json",
            HTTP_AUTHORIZATION=self.auth_header,
        )
        self.assertEqual(response.status_code, 403)
