CREATE DATABASE IF NOT EXISTS estadistica_acp_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE estadistica_acp_db;

CREATE TABLE IF NOT EXISTS usuario (
  id INT NOT NULL AUTO_INCREMENT,
  username VARCHAR(120) NOT NULL,
  email VARCHAR(120) NOT NULL,
  psw CHAR(64) NOT NULL,
  Apellidos VARCHAR(120) NOT NULL,
  Nombres VARCHAR(120) NOT NULL,
  rol ENUM('Administrador', 'Usuario') NOT NULL DEFAULT 'Usuario',
  activo TINYINT(1) NOT NULL DEFAULT 1,
  creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_usuario_username (username),
  UNIQUE KEY uq_usuario_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS historial_acp (
  id INT NOT NULL AUTO_INCREMENT,
  usuario_id INT NOT NULL,
  titulo VARCHAR(160) NULL,
  parametros_json LONGTEXT NOT NULL,
  resultados_json LONGTEXT NOT NULL,
  fecha_ejecucion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_historial_usuario (usuario_id),
  CONSTRAINT fk_historial_usuario
    FOREIGN KEY (usuario_id) REFERENCES usuario (id)
    ON DELETE CASCADE
    ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Usuarios de prueba (contraseñas de ejemplo: "12345" y "250482")
INSERT IGNORE INTO usuario (username, email, psw, Apellidos, Nombres, rol) VALUES
('admin', 'admin@prueba.edu.pe', SHA2('12345', 256), 'SISTEMA', 'ADMIN', 'Administrador'),
('elmer', 'quispeponce@unap.edu.pe', SHA2('250482', 256), 'QUISPE PONCE', 'ELMER GABRIEL', 'Usuario'),
('invitado', 'invitado@prueba.edu.pe', SHA2('12345', 256), 'PRUEBA', 'INVITADO', 'Usuario');