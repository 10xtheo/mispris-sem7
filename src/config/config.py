from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Синхронный драйвер psycopg2 используется и приложением, и Alembic
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/mispis_sem7"
    APP_TITLE: str = "МиСПрИС: изделия, технологии, конфигурации и заказы"
    APP_VERSION: str = "4.0.0"
    SQL_ECHO: bool = False
    HTTP_ALLOWED_HOSTS: list[str] = ["127.0.0.1", "localhost"]

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
