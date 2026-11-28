import re

from mysql.connector.errors import IntegrityError
from app.repositories.subject_repository import (
    SubjectRepository
)


class SubjectService:

    @staticmethod
    def validate(name, description, color):

        name = name.strip()
        description = description.strip()
        color = color.strip()

        if not name or len(name) > 100:
            raise ValueError(
                "Subject name must contain 1–100 characters."
            )

        if len(description) > 3000:
            raise ValueError(
                "Description cannot exceed 3000 characters."
            )

        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Invalid subject color.")

        return name, description, color

    @staticmethod
    def create(user_id, name, description, color):

        name, description, color = (
            SubjectService.validate(
                name,
                description,
                color
            )
        )

        try:
            return SubjectRepository.create(
                user_id,
                name,
                description,
                color
            )

        except IntegrityError as error:

            if error.errno == 1062:
                raise ValueError(
                    "A subject with this name already exists."
                ) from error

            raise

    @staticmethod
    def update(user_id, subject_id,
               name, description, color):

        name, description, color = (
            SubjectService.validate(
                name,
                description,
                color
            )
        )

        try:
            SubjectRepository.update(
                user_id,
                subject_id,
                name,
                description,
                color
            )

        except IntegrityError as error:

            if error.errno == 1062:
                raise ValueError(
                    "A subject with this name already exists."
                ) from error

            raise