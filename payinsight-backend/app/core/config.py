from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "payinsight-backend"
    env: str = "dev"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:3000"
    postgres_dsn: str = "postgresql://payinsight:payinsight@localhost:5432/payinsight"
    redis_url: str = "redis://localhost:6379/0"
    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8123
    clickhouse_database: str = "default"
    clickhouse_user: str = "default"
    clickhouse_password: str = ""
    qdrant_url: str = "http://localhost:6333"
    cube_api_url: str = "http://localhost:4000/cubejs-api/v1"
    cube_api_secret: str = "payinsight_cube_secret"
    llm_base_url: str = "http://127.0.0.1:11434/v1"
    llm_model_name: str = "Qwen3.5-9B-Q4_K_M.gguf"
    llm_api_key: str = "not_required"
    llm_timeout_seconds: int = 30

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
