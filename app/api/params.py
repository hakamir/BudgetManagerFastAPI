from typing import Annotated

from fastapi import Query

# Required on every endpoint returning translated content: the client states the
# language it expects, the server never guesses. Missing translations fall back
# to en-US (app.domain.i18n). 10 characters, as translation locales are stored.
Locale = Annotated[
    str,
    Query(min_length=2, max_length=10, description="BCP 47 language tag, e.g. fr-FR", examples=["fr-FR"]),
]
