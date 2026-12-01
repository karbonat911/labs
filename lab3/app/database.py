from datetime import datetime, timezone
from typing import Dict, Optional, Set
from app.models import User

fake_users_db: Dict[str, User] = {}
refresh_tokens_blacklist: Set[str] = set()
user_revoked_before: Dict[str, float] = {}


def get_user_by_username(username: str) -> Optional[User]:
    return fake_users_db.get(username)


def create_user(user: User) -> User:
    fake_users_db[user.username] = user
    return user


def blacklist_refresh_token(token: str) -> None:
    refresh_tokens_blacklist.add(token)


def is_token_blacklisted(token: str) -> bool:
    return token in refresh_tokens_blacklist


def revoke_all_user_tokens(username: str) -> float:
    ts = datetime.now(timezone.utc).timestamp()
    user_revoked_before[username] = ts
    return ts


def is_token_revoked_for_user(username: str, issued_at: Optional[float]) -> bool:
    revoked_ts = user_revoked_before.get(username)
    if revoked_ts is None:
        return False
    if issued_at is None:
        return True
    return issued_at < revoked_ts
