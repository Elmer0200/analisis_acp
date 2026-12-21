import json
import os
from typing import Any, Dict, List, Optional
import pymysql
from dotenv import load_dotenv

load_dotenv()


class DatabaseErrorCustom(Exception):
    """Error controlado de conexión o consulta a la base de datos."""


def conectar():
    try:
        return pymysql.connect(
            host=os.getenv("DB_HOST"),
            port=int(os.getenv("DB_PORT", 3306)),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME"),
            cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=10,
            autocommit=False,
        )
    except Exception as exc:
        raise DatabaseErrorCustom(f"No se pudo conectar a la base de datos: {exc}") from exc


def obtener_usuario_por_email(email: str) -> Optional[Dict[str, Any]]:
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            sql = """
                SELECT id, username, email, psw, Apellidos, Nombres, rol, activo
                FROM usuario
                WHERE email = %s
            """
            cursor.execute(sql, (email,))
            return cursor.fetchone()
    except DatabaseErrorCustom:
        raise
    except Exception as exc:
        raise DatabaseErrorCustom(f"Error al consultar usuario: {exc}") from exc
    finally:
        conexion.close()


def obtener_usuario_por_id(usuario_id: int) -> Optional[Dict[str, Any]]:
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            sql = """
                SELECT id, username, email, Apellidos, Nombres, rol, activo, creado_en
                FROM usuario
                WHERE id = %s
            """
            cursor.execute(sql, (usuario_id,))
            return cursor.fetchone()
    except Exception as exc:
        raise DatabaseErrorCustom(f"Error al consultar usuario por ID: {exc}") from exc
    finally:
        conexion.close()


def listar_usuarios() -> List[Dict[str, Any]]:
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            sql = """
                SELECT id, username, email, Apellidos, Nombres, rol, activo, creado_en
                FROM usuario
                ORDER BY id ASC
            """
            cursor.execute(sql)
            return cursor.fetchall()
    except Exception as exc:
        raise DatabaseErrorCustom(f"Error al listar usuarios: {exc}") from exc
    finally:
        conexion.close()


def crear_usuario(
    username: str,
    email: str,
    psw_hash: str,
    apellidos: str,
    nombres: str,
    rol: str = "Usuario",
) -> int:
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            sql = """
                INSERT INTO usuario (username, email, psw, Apellidos, Nombres, rol)
                VALUES (%s, %s, %s, %s, %s, %s)
            """
            cursor.execute(sql, (username, email, psw_hash, apellidos, nombres, rol))
            nuevo_id = cursor.lastrowid
        conexion.commit()
        return int(nuevo_id)
    except pymysql.IntegrityError as exc:
        conexion.rollback()
        raise DatabaseErrorCustom("El correo o nombre de usuario ya está registrado.") from exc
    except Exception as exc:
        conexion.rollback()
        raise DatabaseErrorCustom(f"Error al crear usuario: {exc}") from exc
    finally:
        conexion.close()


def guardar_analisis_acp(
    usuario_id: int,
    parametros: Dict[str, Any],
    resultados: Dict[str, Any],
    titulo: Optional[str] = None,
) -> int:
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            sql = """
                INSERT INTO historial_acp (usuario_id, titulo, parametros_json, resultados_json)
                VALUES (%s, %s, %s, %s)
            """
            cursor.execute(
                sql,
                (
                    usuario_id,
                    titulo,
                    json.dumps(parametros, ensure_ascii=False),
                    json.dumps(resultados, ensure_ascii=False),
                ),
            )
            analisis_id = cursor.lastrowid
        conexion.commit()
        return int(analisis_id)
    except Exception as exc:
        conexion.rollback()
        raise DatabaseErrorCustom(f"Error al guardar análisis ACP: {exc}") from exc
    finally:
        conexion.close()


def listar_historial_acp(usuario_id: Optional[int] = None) -> List[Dict[str, Any]]:
    conexion = conectar()
    try:
        with conexion.cursor() as cursor:
            if usuario_id is not None:
                sql = """
                    SELECT h.id, h.usuario_id, u.email, h.titulo, h.parametros_json,
                           h.resultados_json, h.fecha_ejecucion
                    FROM historial_acp h
                    INNER JOIN usuario u ON h.usuario_id = u.id
                    WHERE h.usuario_id = %s
                    ORDER BY h.fecha_ejecucion DESC, h.id DESC
                """
                cursor.execute(sql, (usuario_id,))
            else:
                sql = """
                    SELECT h.id, h.usuario_id, u.email, h.titulo, h.parametros_json,
                           h.resultados_json, h.fecha_ejecucion
                    FROM historial_acp h
                    INNER JOIN usuario u ON h.usuario_id = u.id
                    ORDER BY h.fecha_ejecucion DESC, h.id DESC
                """
                cursor.execute(sql)

            filas = cursor.fetchall()
            for fila in filas:
                fila["parametros"] = json.loads(fila.pop("parametros_json"))
                fila["resultados"] = json.loads(fila.pop("resultados_json"))
                if fila.get("fecha_ejecucion") is not None:
                    fila["fecha_ejecucion"] = str(fila["fecha_ejecucion"])
            return filas
    except Exception as exc:
        raise DatabaseErrorCustom(f"Error al consultar historial ACP: {exc}") from exc
    finally:
        conexion.close()