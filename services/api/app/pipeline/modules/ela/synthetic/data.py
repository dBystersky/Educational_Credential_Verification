"""Randomised content pools for synthetic credential documents.

Institution names are real (plain text only, no logos/crests reproduced -
see render.py) since the pipeline's OCR/metadata modules already work
against real institution names elsewhere in this project. Everything else -
people, student numbers, marks - is fabricated.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

FIRST_NAMES = [
    "Olivia", "Liam", "Ava", "Noah", "Isla", "Ethan", "Mia", "Jack", "Amelia",
    "Lucas", "Charlotte", "Oliver", "Grace", "William", "Chloe", "James",
    "Zoe", "Henry", "Ruby", "Alexander", "Priya", "Wei", "Fatima", "Diego",
    "Yuki", "Aroha", "Sione", "Mei", "Arjun", "Sofia",
]

LAST_NAMES = [
    "Nguyen", "Smith", "Kumar", "Chen", "Walker", "Patel", "Robinson", "Kim",
    "Anderson", "Singh", "Wilson", "Tran", "Brown", "Zhang", "Taylor",
    "Ahmed", "Clarke", "Ferreira", "Novak", "Carter", "Okafor", "Petrov",
    "Suzuki", "Dimitriou", "Fitzgerald", "Baptiste",
]

INSTITUTIONS = [
    "Monash University",
    "RMIT University",
    "University of Melbourne",
    "Deakin University",
    "La Trobe University",
    "Swinburne University of Technology",
    "University of Sydney",
    "Queensland University of Technology",
]

DEGREES = [
    "Bachelor of Computer Science",
    "Bachelor of Engineering (Honours)",
    "Bachelor of Business",
    "Bachelor of Arts",
    "Master of Information Technology",
    "Master of Project Management",
    "Master of Data Science",
    "Doctor of Philosophy",
]

# (code_prefix, title) - a course code is code_prefix + a 4-digit number.
COURSE_TITLES = [
    ("FIT", "Fundamentals of Algorithms"),
    ("FIT", "Object Oriented Design and Implementation"),
    ("FIT", "Databases"),
    ("FIT", "Operating Systems"),
    ("FIT", "Artificial Intelligence"),
    ("FIT", "Computer Architecture"),
    ("MAT", "Discrete Mathematics"),
    ("MTH", "Linear Algebra with Applications"),
    ("ENG", "Engineering Mathematics"),
    ("ENG", "Engineering Design"),
    ("BUS", "Understanding the Business Environment"),
    ("BUS", "Business in Society"),
    ("ACC", "Foundation Accounting"),
    ("ECO", "Principles of Economics"),
    ("LAW", "Law and Society"),
    ("MKT", "Marketing and Communication"),
    ("PSY", "Introduction to Psychology"),
    ("LANG", "Comparative Texts"),
]

# (label, min_mark, max_mark) - descending, so a mark picks the first match.
GRADE_BANDS = [
    ("HD", 80, 100),
    ("D", 70, 79),
    ("CR", 60, 69),
    ("P", 50, 59),
    ("N", 0, 49),
]

SIGNATORY_TITLES = [
    "Chancellor",
    "Vice-Chancellor and President",
    "University Secretary and Academic Registrar",
    "Dean of Academic Programs",
]


def grade_for(mark: int) -> str:
    for label, low, high in GRADE_BANDS:
        if low <= mark <= high:
            return label
    return "N"


@dataclass
class UnitRecord:
    year: int
    code: str
    title: str
    credit_points: int
    mark: int
    grade: str


@dataclass
class DocumentRecord:
    given_names: str
    family_name: str
    student_number: str
    institution: str
    degree: str
    day: int
    month: str
    year: int
    units: list[UnitRecord] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.given_names} {self.family_name}"


_MONTHS = [
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December",
]


def random_units(rng: random.Random, count: int, start_year: int) -> list[UnitRecord]:
    units = []
    for i in range(count):
        prefix, title = rng.choice(COURSE_TITLES)
        mark = rng.randint(45, 99)
        units.append(
            UnitRecord(
                year=start_year + i // 4,
                code=f"{prefix}{rng.randint(1000, 4999)}",
                title=title,
                credit_points=rng.choice([6, 12]),
                mark=mark,
                grade=grade_for(mark),
            )
        )
    return units


def random_document(rng: random.Random | None = None) -> DocumentRecord:
    rng = rng or random.Random()
    return DocumentRecord(
        given_names=rng.choice(FIRST_NAMES),
        family_name=rng.choice(LAST_NAMES),
        student_number=str(rng.randint(30_000_000, 39_999_999)),
        institution=rng.choice(INSTITUTIONS),
        degree=rng.choice(DEGREES),
        day=rng.randint(1, 28),
        month=rng.choice(_MONTHS),
        year=rng.randint(2019, 2025),
        units=random_units(rng, count=rng.randint(6, 14), start_year=rng.randint(2019, 2023)),
    )
