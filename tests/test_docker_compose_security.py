# Інструмент: Copilot; Claude — перевірки непривілейованого USER у Dockerfile
# та обов'язкового JWT_SECRET у compose.
# Застосування: регресійні перевірки секретів, безпечного встановлення залежностей
# і запуску контейнера API не від root.
# Верифікація: тести пройшли локально; тест USER падав до зміни Dockerfile.
#
# Інструмент: Claude Code — перевірки образу й скрипта резервного копіювання
# (deploy/backup).
# Верифікація: тести пройшли локально; тест порядку шифрування падав на
# навмисно зіпсованій копії backup.sh.

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
DOCKERFILES = ["Dockerfile", "deploy/backup/Dockerfile"]


def test_postgres_password_is_external_and_required():
    compose = (ROOT / "docker-compose.yml").read_text()

    expected_password = (
        "POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD must be set}"
    )
    assert expected_password in compose
    assert "POSTGRES_PASSWORD:-" not in compose
    assert "DATABASE_URL:" in compose


def test_jwt_secret_is_external_and_required():
    compose = (ROOT / "docker-compose.yml").read_text()

    # Without it the API signs tokens with the public development fallback
    # from auth._secret(), so anyone could forge a valid token.
    assert "JWT_SECRET: ${JWT_SECRET:?JWT_SECRET must be set}" in compose
    assert "JWT_SECRET:-" not in compose


def test_ci_pipelines_do_not_define_postgres_password():
    workflows = ROOT.joinpath(".github", "workflows")

    for workflow in workflows.glob("*.yml"):
        assert "POSTGRES_PASSWORD" not in workflow.read_text()


def test_dependency_installations_require_binary_wheels():
    files = [
        ROOT / ".github" / "workflows" / "ci.yml",
        ROOT / ".github" / "workflows" / "deploy-api-docs.yml",
        ROOT / ".github" / "workflows" / "static-analysis.yml",
        ROOT / "Dockerfile",
    ]

    for path in files:
        text = path.read_text()
        for line in text.splitlines():
            if "pip install" in line and "-r " in line:
                assert "--only-binary=:all:" in line, path


@pytest.mark.parametrize("dockerfile", DOCKERFILES)
def test_container_runs_as_non_root_user(dockerfile):
    lines = (ROOT / dockerfile).read_text().splitlines()
    instructions = [line.split(maxsplit=1) for line in lines if line[:1].isupper()]
    keywords = [parts[0] for parts in instructions]
    assert "USER" in keywords, "Dockerfile must switch to a non-root USER"

    last_user = len(keywords) - 1 - keywords[::-1].index("USER")
    assert last_user < keywords.index("CMD")
    assert instructions[last_user][1].strip() not in {"root", "0", "0:0"}


@pytest.mark.parametrize("dockerfile", DOCKERFILES)
def test_base_images_are_pinned(dockerfile):
    for line in (ROOT / dockerfile).read_text().splitlines():
        if line.startswith("FROM "):
            image = line.split()[1]
            assert ":" in image and not image.endswith(":latest"), line


def test_backup_is_encrypted_before_upload():
    script = (ROOT / "deploy" / "backup" / "backup.sh").read_text()

    # A failed pg_dump must fail the job instead of uploading a stub.
    assert "set -o pipefail" in script
    assert script.index("age --encrypt") < script.index("rclone copyto")
    # Only the public key may be configured where the job runs.
    assert "BACKUP_AGE_IDENTITY" not in script


def test_backup_secrets_are_required_not_defaulted():
    script = (ROOT / "deploy" / "backup" / "backup.sh").read_text()

    for name in (
        "BACKUP_AGE_RECIPIENT",
        "BACKUP_S3_ACCESS_KEY_ID",
        "BACKUP_S3_SECRET_ACCESS_KEY",
    ):
        assert f': "${{{name}:?' in script, name
