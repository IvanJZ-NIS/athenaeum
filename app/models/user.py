from dataclasses import dataclass


@dataclass
class User:

    user_id: int
    username: str
    display_name: str
    email: str
    password_hash: str
    role: str
    is_active: bool

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_learner(self) -> bool:
        return self.role == "learner"