from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from acp_logic import (
    ACPRequest,
    ACPErrorCustom,
    LoginRequest,
    UsuarioCreateRequest,
    ejecutar_acp,
)
from auth import (
    AuthErrorCustom,
    autenticar_usuario,
    crear_token_acceso,
    hashear_password_sha256,
    obtener_usuario_actual,
    requerir_roles,
)
from database import (
    DatabaseErrorCustom,
    conectar,
    crear_usuario,
    guardar_analisis_acp,
    listar_historial_acp,
    listar_usuarios,
    obtener_usuario_por_id,
)

app = FastAPI(
    title="API REST para Análisis Multivariado (ACP)",
    description="API estadístico-computacional en FastAPI para reducción de dimensionalidad mediante ACP, con JWT, roles y persistencia en MySQL.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RolUpdateRequest(BaseModel):
    rol: str = Field(..., pattern="^(Administrador|Usuario)$")
    activo: Optional[bool] = None


def respuesta_exito(mensaje: str, resultados: Any, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "estado": "success",
            "mensaje": mensaje,
            "resultados": resultados,
        },
    )


def respuesta_error(
    mensaje: str,
    errores: List[Dict[str, str]],
    status_code: int = 400,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "estado": "error",
            "mensaje": mensaje,
            "errores": errores,
        },
    )


# =====================================
# MANEJO GLOBAL DE EXCEPCIONES
# =====================================

@app.exception_handler(RequestValidationError)
async def validacion_exception_handler(request: Request, exc: RequestValidationError):
    errores_formateados = []
    for err in exc.errors():
        loc = [str(item) for item in err.get("loc", []) if item != "body"]
        campo = ".".join(loc) if loc else "cuerpo"
        errores_formateados.append({
            "campo": campo,
            "detalle": err.get("msg", "Dato inválido"),
        })
    return respuesta_error(
        mensaje="Los datos enviados son incorrectos",
        errores=errores_formateados,
        status_code=422,
    )


@app.exception_handler(AuthErrorCustom)
async def auth_exception_handler(request: Request, exc: AuthErrorCustom):
    return respuesta_error(
        mensaje=exc.detalle,
        errores=[{"campo": exc.campo, "detalle": exc.detalle}],
        status_code=exc.status_code,
    )


@app.exception_handler(ACPErrorCustom)
async def acp_exception_handler(request: Request, exc: ACPErrorCustom):
    return respuesta_error(
        mensaje=exc.detalle,
        errores=[{"campo": exc.campo, "detalle": exc.detalle}],
        status_code=exc.status_code,
    )


@app.exception_handler(DatabaseErrorCustom)
async def db_exception_handler(request: Request, exc: DatabaseErrorCustom):
    return respuesta_error(
        mensaje="Error de base de datos",
        errores=[{"campo": "base_de_datos", "detalle": str(exc)}],
        status_code=500,
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detalle = exc.detail if isinstance(exc.detail, str) else "Error en la solicitud"
    return respuesta_error(
        mensaje=detalle,
        errores=[{"campo": "http", "detalle": detalle}],
        status_code=exc.status_code,
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    return respuesta_error(
        mensaje="Ocurrió un error interno inesperado",
        errores=[{"campo": "servidor", "detalle": str(exc)}],
        status_code=500,
    )


# =====================================
# RUTA PRINCIPAL Y SALUD
# =====================================

@app.get("/", tags=["General"])
def inicio():
    ruta_frontend = Path(__file__).resolve().parent / "frontend" / "index.html"
    if ruta_frontend.exists():
        return FileResponse(ruta_frontend)
    return respuesta_exito(
        mensaje="API de Análisis Multivariado (ACP) activa",
        resultados={
            "servicio": "API ACP",
            "documentacion": "/docs",
        },
    )


@app.get("/health", tags=["General"])
def estado_servicio():
    return respuesta_exito(
        mensaje="Servicio operando correctamente",
        resultados={"estado_api": "online"},
    )


# =====================================
# AUTENTICACIÓN (JWT)
# =====================================

@app.post("/login", tags=["Autenticación"])
def login(datos: LoginRequest):
    usuario = autenticar_usuario(datos.email, datos.psw)
    token = crear_token_acceso(usuario)
    return respuesta_exito(
        mensaje="Inicio de sesión exitoso",
        resultados={
            "access_token": token,
            "token_type": "bearer",
            "usuario": {
                "id": usuario["id"],
                "email": usuario["email"],
                "username": usuario["username"],
                "Nombres": usuario["Nombres"],
                "Apellidos": usuario["Apellidos"],
                "rol": usuario["rol"],
            },
        },
    )


@app.get("/mi-perfil", tags=["Autenticación"])
def mi_perfil(usuario_actual: Dict[str, Any] = Depends(obtener_usuario_actual)):
    return respuesta_exito(
        mensaje="Perfil obtenido correctamente",
        resultados=usuario_actual,
    )


# =====================================
# GESTIÓN DE USUARIOS (SOLO ADMINISTRADOR)
# =====================================

@app.get("/usuarios", tags=["Administración de Usuarios"])
def get_usuarios(
    _admin: Dict[str, Any] = Depends(requerir_roles(["Administrador"])),
):
    usuarios = listar_usuarios()
    return respuesta_exito(
        mensaje="Usuarios recuperados correctamente",
        resultados={"total": len(usuarios), "usuarios": usuarios},
    )


@app.post("/usuarios", tags=["Administración de Usuarios"])
def post_usuario(
    datos: UsuarioCreateRequest,
    _admin: Dict[str, Any] = Depends(requerir_roles(["Administrador"])),
):
    psw_hash = hashear_password_sha256(datos.psw)
    nuevo_id = crear_usuario(
        username=datos.username,
        email=datos.email,
        psw_hash=psw_hash,
        apellidos=datos.Apellidos,
        nombres=datos.Nombres,
        rol=datos.rol,
    )
    usuario_creado = obtener_usuario_por_id(nuevo_id)
    return respuesta_exito(
        mensaje="Usuario creado correctamente",
        resultados=usuario_creado,
        status_code=201,
    )


@app.put("/usuarios/{usuario_id}", tags=["Administración de Usuarios"])
def put_usuario(
    usuario_id: int,
    datos: RolUpdateRequest,
    _admin: Dict[str, Any] = Depends(requerir_roles(["Administrador"])),
):
    usuario = obtener_usuario_por_id(usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario indicado no existe")

    activo_valor = int(datos.activo) if datos.activo is not None else int(usuario["activo"])
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE usuario SET rol = %s, activo = %s WHERE id = %s",
                (datos.rol, activo_valor, usuario_id),
            )
        conexion.commit()
    except Exception as exc:
        conexion.rollback()
        raise DatabaseErrorCustom(f"Error al actualizar usuario: {exc}") from exc
    finally:
        conexion.close()

    actualizado = obtener_usuario_por_id(usuario_id)
    return respuesta_exito(
        mensaje="Usuario actualizado correctamente",
        resultados=actualizado,
    )


@app.delete("/usuarios/{usuario_id}", tags=["Administración de Usuarios"])
def delete_usuario(
    usuario_id: int,
    admin_actual: Dict[str, Any] = Depends(requerir_roles(["Administrador"])),
):
    if usuario_id == admin_actual["id"]:
        raise HTTPException(status_code=400, detail="No puedes eliminar tu propio usuario administrador")

    usuario = obtener_usuario_por_id(usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="El usuario indicado no existe")

    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute("DELETE FROM usuario WHERE id = %s", (usuario_id,))
        conexion.commit()
    except Exception as exc:
        conexion.rollback()
        raise DatabaseErrorCustom(f"Error al eliminar usuario: {exc}") from exc
    finally:
        conexion.close()

    return respuesta_exito(
        mensaje="Usuario eliminado correctamente",
        resultados={"id_eliminado": usuario_id},
    )


# =====================================
# ANÁLISIS ACP E HISTORIAL
# =====================================

@app.post("/api/acp/calcular", tags=["Análisis Multivariado ACP"])
def calcular_acp_endpoint(
    peticion: ACPRequest,
    usuario_actual: Dict[str, Any] = Depends(requerir_roles(["Administrador", "Usuario"])),
):
    resultados_acp = ejecutar_acp(peticion)

    parametros_guardados = {
        "titulo": peticion.titulo,
        "n_componentes": peticion.n_componentes,
        "estandarizar": peticion.estandarizar,
        "observaciones": [obs.model_dump() for obs in peticion.observaciones],
    }

    registro_id = guardar_analisis_acp(
        usuario_id=usuario_actual["id"],
        parametros=parametros_guardados,
        resultados=resultados_acp,
        titulo=peticion.titulo,
    )

    return respuesta_exito(
        mensaje="Análisis ACP realizado y guardado correctamente",
        resultados={
            "id_analisis": registro_id,
            "ejecutado_por": usuario_actual["email"],
            "acp": resultados_acp,
        },
    )


@app.get("/api/acp/historial", tags=["Análisis Multivariado ACP"])
def consultar_historial(
    usuario_actual: Dict[str, Any] = Depends(requerir_roles(["Administrador", "Usuario"])),
):
    if usuario_actual["rol"] == "Administrador":
        registros = listar_historial_acp(usuario_id=None)
    else:
        registros = listar_historial_acp(usuario_id=usuario_actual["id"])

    return respuesta_exito(
        mensaje="Historial de análisis ACP recuperado correctamente",
        resultados={
            "rol_consultante": usuario_actual["rol"],
            "total": len(registros),
            "analisis": registros,
        },
    )


@app.delete("/api/acp/historial/{analisis_id}", tags=["Análisis Multivariado ACP"])
def eliminar_analisis(
    analisis_id: int,
    usuario_actual: Dict[str, Any] = Depends(requerir_roles(["Administrador", "Usuario"])),
):
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            cursor.execute("SELECT id, usuario_id FROM historial_acp WHERE id = %s", (analisis_id,))
            registro = cursor.fetchone()
            if not registro:
                raise HTTPException(status_code=404, detail="El análisis indicado no existe")

            if usuario_actual["rol"] != "Administrador" and registro["usuario_id"] != usuario_actual["id"]:
                raise AuthErrorCustom(
                    "Solo puedes eliminar tus propios análisis o ser Administrador",
                    status_code=403,
                    campo="historial",
                )

            cursor.execute("DELETE FROM historial_acp WHERE id = %s", (analisis_id,))
        conexion.commit()
    except (HTTPException, AuthErrorCustom):
        raise
    except Exception as exc:
        conexion.rollback()
        raise DatabaseErrorCustom(f"Error al eliminar análisis: {exc}") from exc
    finally:
        conexion.close()

    return respuesta_exito(
        mensaje="Análisis eliminado correctamente",
        resultados={"id_eliminado": analisis_id},
    )