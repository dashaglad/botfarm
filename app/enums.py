from enum import StrEnum


class UserEnv(StrEnum):
    PROD = "prod"
    PREPROD = "preprod"
    STAGE = "stage"


class UserDomain(StrEnum):
    CANARY = "canary"
    REGULAR = "regular"
