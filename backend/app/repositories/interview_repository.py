from sqlalchemy.orm import Session

from app.models.interview import MockInterview, MockInterviewQuestion


class InterviewRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_owned(self, interview_id: int, user_id: int) -> MockInterview | None:
        return (
            self.db.query(MockInterview)
            .filter(
                MockInterview.id == interview_id,
                MockInterview.user_id == user_id,
                MockInterview.is_deleted == 0,
            )
            .first()
        )

    def add(self, row: MockInterview) -> MockInterview:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def save(self, row: MockInterview) -> MockInterview:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def soft_delete(self, row: MockInterview) -> None:
        row.is_deleted = 1
        self.db.add(row)
        self.db.commit()

    def add_questions(self, rows: list[MockInterviewQuestion]) -> list[MockInterviewQuestion]:
        self.db.add_all(rows)
        self.db.commit()
        for r in rows:
            self.db.refresh(r)
        return rows

    def list_questions(self, interview_id: int, user_id: int) -> list[MockInterviewQuestion]:
        return (
            self.db.query(MockInterviewQuestion)
            .filter(
                MockInterviewQuestion.interview_id == interview_id,
                MockInterviewQuestion.user_id == user_id,
            )
            .order_by(MockInterviewQuestion.sort_order.asc())
            .all()
        )

    def get_question_owned(
        self, question_id: int, interview_id: int, user_id: int
    ) -> MockInterviewQuestion | None:
        return (
            self.db.query(MockInterviewQuestion)
            .filter(
                MockInterviewQuestion.id == question_id,
                MockInterviewQuestion.interview_id == interview_id,
                MockInterviewQuestion.user_id == user_id,
            )
            .first()
        )

    def save_question(self, row: MockInterviewQuestion) -> MockInterviewQuestion:
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_owned(self, user_id: int, page: int, page_size: int) -> tuple[list[MockInterview], int]:
        q = self.db.query(MockInterview).filter(
            MockInterview.user_id == user_id,
            MockInterview.is_deleted == 0,
        )
        total = q.count()
        items = (
            q.order_by(MockInterview.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def count_answers(self, interview_id: int, user_id: int) -> int:
        return (
            self.db.query(MockInterviewQuestion)
            .filter(
                MockInterviewQuestion.interview_id == interview_id,
                MockInterviewQuestion.user_id == user_id,
                MockInterviewQuestion.answer_text.isnot(None),
                MockInterviewQuestion.answer_text != "",
            )
            .count()
        )
