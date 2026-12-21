import math
from typing import Any, Dict, List, Literal, Optional
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, field_validator, model_validator
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler


class ACPErrorCustom(Exception):
    """Error controlado en validación o cálculo estadístico de ACP."""

    def __init__(self, detalle: str, status_code: int = 422, campo: str = "datos"):
        super().__init__(detalle)
        self.detalle = detalle
        self.status_code = status_code
        self.campo = campo


# =====================================
# MODELOS DE ENTRADA (PYDANTIC)
# =====================================

class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=120, description="Correo electrónico del usuario")
    psw: str = Field(..., min_length=1, max_length=128, description="Contraseña del usuario")


class UsuarioCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=120)
    email: str = Field(..., min_length=5, max_length=120)
    psw: str = Field(..., min_length=4, max_length=128)
    Apellidos: str = Field(..., min_length=2, max_length=120)
    Nombres: str = Field(..., min_length=2, max_length=120)
    rol: Literal["Administrador", "Usuario"] = Field(default="Usuario")


class ObservacionACP(BaseModel):
    id: str = Field(..., min_length=1, max_length=100, description="Identificador de la observación o fila")
    variables: Dict[str, float] = Field(
        ...,
        min_length=2,
        description="Diccionario con nombres de variables y valores numéricos finitos",
    )

    @field_validator("variables")
    @classmethod
    def validar_valores_numericos(cls, variables: Dict[str, float]) -> Dict[str, float]:
        for nombre_var, valor in variables.items():
            if not nombre_var or not nombre_var.strip():
                raise ValueError("El nombre de cada variable no puede estar vacío.")
            if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                raise ValueError(f"La variable '{nombre_var}' debe tener un valor numérico.")
            if math.isnan(float(valor)) or math.isinf(float(valor)):
                raise ValueError(f"La variable '{nombre_var}' no puede ser NaN ni infinito.")
        return variables


class ACPRequest(BaseModel):
    titulo: Optional[str] = Field(
        default="Análisis ACP",
        max_length=160,
        description="Título descriptivo del análisis",
    )
    n_componentes: Optional[int] = Field(
        default=None,
        ge=1,
        le=50,
        description="Número de componentes principales a conservar (si se omite, usa el máximo posible)",
    )
    estandarizar: bool = Field(
        default=True,
        description="Estandariza las variables (media 0, desviación 1) antes de aplicar ACP",
    )
    observaciones: List[ObservacionACP] = Field(
        ...,
        min_length=2,
        description="Lista de observaciones (mínimo 2 filas)",
    )

    @model_validator(mode="after")
    def validar_consistencia_matriz(self) -> "ACPRequest":
        claves_base = list(self.observaciones[0].variables.keys())
        set_base = set(claves_base)

        if len(set_base) < 2:
            raise ValueError("Se requieren al menos 2 variables numéricas distintas para ejecutar ACP.")

        for idx, obs in enumerate(self.observaciones[1:], start=2):
            claves_actuales = set(obs.variables.keys())
            if claves_actuales != set_base:
                raise ValueError(
                    f"La observación #{idx} ('{obs.id}') no tiene exactamente las mismas variables que la primera."
                )
        return self


# =====================================
# CÁLCULO ESTADÍSTICO REAL DE ACP
# =====================================

def ejecutar_acp(peticion: ACPRequest) -> Dict[str, Any]:
    ids = [obs.id for obs in peticion.observaciones]
    nombres_vars = list(peticion.observaciones[0].variables.keys())

    df = pd.DataFrame([obs.variables for obs in peticion.observaciones], index=ids)[nombres_vars]

    if df.isna().any().any():
        raise ACPErrorCustom("Existen valores nulos o faltantes en la matriz de datos.", status_code=422, campo="observaciones")

    matriz = df.to_numpy(dtype=float)
    n_filas, n_cols = matriz.shape
    max_componentes = min(n_filas, n_cols)

    k = peticion.n_componentes if peticion.n_componentes is not None else max_componentes
    if k > max_componentes:
        raise ACPErrorCustom(
            f"n_componentes ({k}) no puede superar el mínimo entre observaciones y variables ({max_componentes}).",
            status_code=422,
            campo="n_componentes",
        )

    # Verificar que exista variabilidad mínima en los datos
    if float(np.var(matriz, axis=0).sum()) == 0.0:
        raise ACPErrorCustom(
            "Todas las variables tienen varianza cero; no es posible extraer componentes principales.",
            status_code=422,
            campo="observaciones",
        )

    try:
        if peticion.estandarizar:
            scaler = StandardScaler()
            matriz_procesada = scaler.fit_transform(matriz)
        else:
            matriz_procesada = matriz

        pca = PCA(n_components=k)
        scores = pca.fit_transform(matriz_procesada)

        nombres_cp = [f"CP{i + 1}" for i in range(k)]

        # Varianza explicada y autovalores
        varianza_ratio = [round(float(v), 6) for v in pca.explained_variance_ratio_]
        autovalores = [round(float(val), 6) for val in pca.explained_variance_]
        varianza_acumulada = round(float(np.sum(pca.explained_variance_ratio_)), 6)

        # Cargas (loadings): variables en filas, componentes en columnas
        cargas_df = pd.DataFrame(pca.components_.T, index=nombres_vars, columns=nombres_cp)
        cargas_formateadas = {
            cp: {var: round(float(cargas_df.loc[var, cp]), 6) for var in nombres_vars}
            for cp in nombres_cp
        }

        # Puntuaciones / coordenadas de cada observación
        scores_formateados = [
            {
                "id": ids[i],
                "componentes": {
                    nombres_cp[j]: round(float(scores[i, j]), 6) for j in range(k)
                },
            }
            for i in range(n_filas)
        ]

        # Conclusión / interpretación resumida
        pct_acumulado = round(varianza_acumulada * 100, 2)
        cp1_mayor_var = max(cargas_formateadas["CP1"].items(), key=lambda item: abs(item[1]))
        conclusion = (
            f"Con {k} componente(s) principal(es) se explica el {pct_acumulado}% de la varianza total "
            f"de {n_cols} variables en {n_filas} observaciones. En CP1 destaca la variable "
            f"'{cp1_mayor_var[0]}' (carga = {cp1_mayor_var[1]})."
        )

        return {
            "resumen": {
                "n_observaciones": n_filas,
                "n_variables": n_cols,
                "n_componentes": k,
                "estandarizado": peticion.estandarizar,
                "varianza_explicada_ratio": {
                    nombres_cp[i]: varianza_ratio[i] for i in range(k)
                },
                "varianza_explicada_porcentaje": {
                    nombres_cp[i]: round(varianza_ratio[i] * 100, 2) for i in range(k)
                },
                "varianza_acumulada_ratio": varianza_acumulada,
                "varianza_acumulada_porcentaje": pct_acumulado,
                "autovalores": {
                    nombres_cp[i]: autovalores[i] for i in range(k)
                },
            },
            "cargas": cargas_formateadas,
            "scores": scores_formateados,
            "conclusion": conclusion,
        }
    except ACPErrorCustom:
        raise
    except Exception as exc:
        raise ACPErrorCustom(f"Error durante el cálculo de ACP: {exc}", status_code=500, campo="calculo_acp")