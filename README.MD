# ◆ ULTRA-T // System Nanotech Updater

Utilidad de escritorio para Windows construida con **Python**, **CustomTkinter** y **winget**, con estética oscura y verde neón inspirada en Ultra-T para revisar actualizaciones, instalar paquetes, gestionar exclusiones y respaldar tu configuración.

## Características

* **Escaneo y actualización con `winget`:** detecta paquetes pendientes, permite seleccionar con checkboxes, actualizar un paquete puntual (`⚡`) o lanzar actualización masiva (`ACTUALIZAR TODO`).
* **Opciones de ejecución:** soporta modo silencioso (`--silent`), inclusión de versiones desconocidas (`--include-unknown`) y alcance (`auto`, `user`, `machine`).
* **Buscador e instalador rápido:** pestaña **INSTALAR** para buscar paquetes en `winget` e instalarlos desde la interfaz.
* **Respaldo, ignorados e historial:** exporta e importa listados de paquetes (`winget export` / `winget import`), excluye programas específicos en `config.json` y registra acciones en `history.json`.

## Instalación rápida (recomendado para usuarios)

1. Entrá a la sección **Releases** de este repositorio y descargá el instalador `ULTRA-T_Setup_2.1.0.exe`.
2. Ejecutá el instalador y seguí los pasos del asistente en español.
3. Abrí **ULTRA-T** desde el menú Inicio o el acceso directo creado.

> **Nota sobre Windows SmartScreen / antivirus:** al tratarse de un ejecutable sin firma digital comercial, Windows puede mostrar un aviso la primera vez. Si confiás en el origen, hacé clic en **Más información** y luego en **Ejecutar de todas formas**.

## Requisitos

* **Sistema operativo:** Windows 10 o Windows 11.
* **Gestor de paquetes:** `winget` (instalado por defecto en la mayoría de sistemas Windows actualizados mediante *App Installer*).
* **Permisos:** algunos instaladores o actualizaciones del sistema pueden requerir ejecutar **ULTRA-T** como administrador.

## Ejecutar desde el código fuente

```bash
pip install customtkinter
python ultra_t.py
```

Para generar el ejecutable y el instalador local:

```bash
python -m PyInstaller --noconfirm --onefile --windowed --name Ultra-T --icon=ultra_t.ico --collect-all customtkinter ultra_t.py
```

Luego compilá `installer.iss` con **Inno Setup** para obtener el instalador en `installer_output/`.
