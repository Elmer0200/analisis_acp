from datetime import datetime, timedelta, timezone
import hashlib
import os
from typing import Any, Dict, List
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from database import obtener_usuario_por_email

load_dotenv()

CLAVE_SECRETA = os.getenv("CLAVE_SECRETA", "clave_temporal_insegura_cambiar")
ALGORITMO = os.getenv("ALGORITMO_JWT", "HS256")
EXPIRACION_HORAS = int(os.getenv("EXPIRACION_HORAS", "2"))

seguridad = HTTPBearer(auto_error=False)


class AuthErrorCustom(Exception):
    """Error controlado de autenticación o autorización."""

    def __init__(self, detalle: str, status_code: int = 401, campo: str = "autorizacion"):
        super().__init__(detalle)
        self.detalle = detalle
        self.status_code = status_code
        self.campo = campo


def hashear_password_sha256(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def autenticar_usuario(email: str, password: str) -> Dict[str, Any]:
    usuario = obtener_usuario_por_email(email)
    if not usuario:
        raise AuthErrorCustom("Correo o contraseña incorrectos", status_code=401, campo="credenciales")

    if not usuario.get("activo", 1):
        raise AuthErrorCustom("El usuario se encuentra inactivo", status_code=403, campo="usuario")

    hash_ingresado = hashear_password_sha256(password)
    if hash_ingresado != usuario["psw"]:
        raise AuthErrorCustom("Correo o contraseña incorrectos", status_code=401, campo="credenciales")

    return usuario


def crear_token_acceso(usuario: Dict[str, Any]) -> str:
    payload = {
        "sub": usuario["email"],
        "user_id": usuario["id"],
        "rol": usuario["rol"],
        "exp": datetime.now(timezone.utc) + timedelta(hours=EXPIRACION_HORAS),
    }
    return jwt.encode(payload, CLAVE_SECRETA, algorithm=ALGORITMO)


def obtener_usuario_actual(
    credenciales: HTTPAuthorizationCredentials = Depends(seguridad),
) -> Dict[str, Any]:
    if credenciales is None or not credenciales.credentials:
        raise AuthErrorCustom("Token de acceso ausente", status_code=401, campo="token")

    try:
        datos = jwt.decode(credenciales.credentials, CLAVE_SECRETA, algorithms=[ALGORITMO])
        email = datos.get("sub")
        rol = datos.get("rol")
        if not email or not rol:
            raise AuthErrorCustom("Token incompleto o inválido", status_code=401, campo="token")

        usuario = obtener_usuario_por_email(email)
        if not usuario or not usuario.get("activo", 1):
            raise AuthErrorCustom("Usuario no válido o inactivo", status_code=401, campo="token")

        return {
            "id": usuario["id"],
            "email": usuario["email"],
            "username": usuario["username"],
            "Nombres": usuario["Nombres"],
            "Apellidos": usuario["Apellidos"],
            "rol": usuario["rol"],
        }
    except AuthErrorCustom:
        raise
    except jwt.ExpiredSignatureError:
        raise AuthErrorCustom("El token ha expirado", status_code=401, campo="token")
    except jwt.InvalidTokenError:
        raise AuthErrorCustom("Token inválido", status_code=401, campo="token")


def requerir_roles(roles_permitidos: List[str]):
    def validador_rol(usuario_actual: Dict[str, Any] = Depends(obtener_usuario_actual)) -> Dict[str, Any]:
        if usuario_actual.get("rol") not in roles_permitidos:
            raise AuthErrorCustom(
                "No tiene permisos suficientes para realizar esta acción",
                status_code=403,
                campo="rol",
            )
        return usuario_actual

    return validador_rol