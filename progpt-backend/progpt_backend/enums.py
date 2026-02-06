from enum import Enum


class UserType(str, Enum):
    MAIN_USER = "main_user"
    END_USER = "end_user"


class Platform(str, Enum):
    MAIN = "main"
    ENDUSER = "enduser"
    SUPERADMIN = "superadmin"
