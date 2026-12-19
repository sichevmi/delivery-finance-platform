import sys
from datetime import datetime
from pathlib import Path
from typing import AsyncGenerator, Generator

import pytest
from app.core.database import Base, get_db
from app.main import app
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).parent.parent))


# Создаём тестовую БД (SQLite в памяти для скорости)
# Если нужна реальная PostgreSQL, можно создать отдельную тестовую БД,
# но для простоты оставим SQLite.
TEST_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Переопределяем зависимость get_db для тестов
def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="function")
def test_db():
    """Создаёт свежую схему БД перед каждым тестом и удаляет после."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(test_db):
    """Возвращает сессию БД для тестов."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client(test_db) -> Generator:
    """Тестовый клиент FastAPI (синхронный) для эндпоинтов."""
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="function")
async def async_client(test_db) -> AsyncGenerator:
    """Асинхронный клиент для тестов (используется редко, но может пригодиться)."""
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


@pytest.fixture
def test_user_data():
    """Данные тестового пользователя."""
    return {"email": "test@example.com", "password": "securepassword123"}


@pytest.fixture
def create_test_user(db_session, test_user_data):
    """Создаёт тестового пользователя в БД (хеширует пароль)."""
    from app.core.security import get_password_hash
    from app.modules.users.models import User

    user = User(
        email=test_user_data["email"],
        hashed_password=get_password_hash(test_user_data["password"]),
        is_active=True,
        role="user",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


# ============================================================
# ФИКСТУРЫ ДЛЯ АВТОРИЗАЦИИ (deliveries / analytics)
# ============================================================


def _create_user_with_token(db_session, email):
    """Создаёт пользователя напрямую в БД и выпускает access-токен.

    Не вызывает /register и /login (bcrypt), чтобы тесты были быстрыми;
    сам флоу регистрации/логина покрыт в test_auth.py.
    """
    from app.core.security import create_access_token
    from app.modules.users.models import User

    user = db_session.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            email=email,
            hashed_password="not-used-in-tests",
            is_active=True,
            role="user",
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
    token = create_access_token(data={"sub": str(user.id), "email": user.email})
    return user, {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_user(db_session, test_user_data):
    """ORM-объект основного тестового пользователя."""
    user, _ = _create_user_with_token(db_session, test_user_data["email"])
    return user


@pytest.fixture
def auth_headers(auth_user):
    """Заголовок Authorization основного тестового пользователя."""
    from app.core.security import create_access_token

    token = create_access_token(data={"sub": str(auth_user.id), "email": auth_user.email})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def second_user_data():
    return {"email": "second@example.com", "password": "secondpass123"}


@pytest.fixture
def second_user(db_session, second_user_data):
    """ORM-объект второго пользователя — для проверки изоляции по user_id."""
    user, _ = _create_user_with_token(db_session, second_user_data["email"])
    return user


@pytest.fixture
def second_user_headers(second_user):
    """Заголовок Authorization второго пользователя."""
    from app.core.security import create_access_token

    token = create_access_token(data={"sub": str(second_user.id), "email": second_user.email})
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# ФАБРИКИ ORM-ОБЪЕКТОВ (для аналитики / сервисов / граничных кейсов)
# ============================================================


@pytest.fixture
def make_shift(db_session):
    """Фабрика смен напрямую в БД: make_shift(user_id, status='active', ...)."""
    from app.modules.deliveries.models import Shift

    def _make(user_id, **kwargs):
        now = kwargs.pop("created_at", datetime.utcnow())
        defaults = dict(
            user_id=user_id,
            start_time=now.isoformat(),
            status="active",
            total_paid_distance=0.0,
            total_idle_distance=0.0,
            orders_count=0,
            total_income=0.0,
            total_expenses=0.0,
            net_profit=0.0,
            duration_seconds=0,
            total_order_time_seconds=0,
            is_synced=True,
            created_at=now,
            updated_at=now,
        )
        defaults.update(kwargs)
        shift = Shift(**defaults)
        db_session.add(shift)
        db_session.commit()
        db_session.refresh(shift)
        return shift

    return _make


@pytest.fixture
def make_order(db_session):
    """Фабрика заказов напрямую в БД: make_order(user_id, shift_id=..., **kwargs)."""
    from app.modules.deliveries.models import Order

    def _make(user_id, **kwargs):
        now = kwargs.pop("created_at", datetime.utcnow())
        defaults = dict(
            user_id=user_id,
            shift_id=kwargs.pop("shift_id", None),
            service_name="Заказ",
            coefficient=1.0,
            delivery_number=1,
            total_paid_distance=0.0,
            total_income=0.0,
            total_expenses=0.0,
            net_profit=0.0,
            total_time_seconds=0,
            shop_address="",
            status="completed",
            is_synced=True,
            created_at=now,
            updated_at=now,
        )
        defaults.update(kwargs)
        order = Order(**defaults)
        db_session.add(order)
        db_session.commit()
        db_session.refresh(order)
        return order

    return _make


@pytest.fixture
def make_delivery(db_session):
    """Фабрика доставок напрямую в БД: make_delivery(order_id, **kwargs)."""
    from app.modules.deliveries.models import Delivery

    def _make(order_id, **kwargs):
        now = datetime.utcnow()
        defaults = dict(
            order_id=order_id,
            number=1,
            client_address="ул. Тестовая, 1",
            apartment="1",
            weight=1.0,
            time_to_shop=60,
            distance_to_shop=1.0,
            time_receiving=30,
            time_to_client=120,
            distance_to_client=2.0,
            time_delivery=30,
            tip=0.0,
            status="completed",
            is_synced=True,
            created_at=now,
            updated_at=now,
        )
        defaults.update(kwargs)
        delivery = Delivery(**defaults)
        db_session.add(delivery)
        db_session.commit()
        db_session.refresh(delivery)
        return delivery

    return _make
