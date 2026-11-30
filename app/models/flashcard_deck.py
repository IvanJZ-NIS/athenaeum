from dataclasses import dataclass


@dataclass(frozen=True)
class CardCounts:
    total: int
    new: int
    learning: int
    due: int
    due_today: int

    @classmethod
    def from_row(cls, row):
        return cls(**{field: int(row[field] or 0) for field in cls.__dataclass_fields__})
