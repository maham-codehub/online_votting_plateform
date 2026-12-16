
import os

class Config:
    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "change-this-secret-key"
    )

    DATABASE = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "voting.db"
    )
