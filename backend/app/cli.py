from __future__ import annotations

import argparse
import asyncio
import base64
import getpass

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.security import generate_recovery_codes, hash_password
from app.repositories.auth_repository import new_auth_user
from app.repositories.registry import get_auth_repository
from app.schemas.auth import RegisterRequest


async def create_admin(email: str, display_name: str, timezone: str) -> None:
    repository = get_auth_repository()
    password = getpass.getpass("Contrasena del administrador: ")
    try:
        payload = RegisterRequest(
            email=email,
            display_name=display_name,
            password=password,
            timezone=timezone,
        )
    except ValidationError:
        raise SystemExit(
            "Datos del administrador no validos. Revisa correo, nombre, zona y longitud de contrasena."
        ) from None
    if await repository.get_user_by_email(str(payload.email)):
        raise SystemExit("Ya existe una cuenta con ese correo.")
    user = new_auth_user(
        str(payload.email),
        payload.display_name,
        hash_password(payload.password),
        payload.timezone,
        role="admin",
    )
    codes = generate_recovery_codes()
    async with repository.atomic() as transaction:
        await transaction.create_user(user)
        await transaction.replace_recovery_codes(user.id, codes)
    print("Administrador creado. Guarda estos codigos de recuperacion:")
    for code in codes:
        print(code)


def main() -> None:
    parser = argparse.ArgumentParser(description="Administracion local de App Medica")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create-admin")
    create.add_argument("--email", "--username", dest="email", required=True)
    create.add_argument("--display-name", required=True)
    create.add_argument("--timezone", default=get_settings().default_timezone)
    subparsers.add_parser("generate-vapid")
    args = parser.parse_args()
    if args.command == "create-admin":
        asyncio.run(create_admin(args.email, args.display_name, args.timezone))
    elif args.command == "generate-vapid":
        generate_vapid()


def generate_vapid() -> None:
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_raw = private_key.private_numbers().private_value.to_bytes(32, "big")
    public_raw = private_key.public_key().public_bytes(
        Encoding.X962,
        PublicFormat.UncompressedPoint,
    )
    print(f"VAPID_PRIVATE_KEY={_base64url(private_raw)}")
    print(f"VAPID_PUBLIC_KEY={_base64url(public_raw)}")


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


if __name__ == "__main__":
    main()
