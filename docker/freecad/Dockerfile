# Headless FreeCAD for integration tests. Put FreeCAD_1.1.4.AppImage (official
# release) next to this file before building; it is not part of the repository.
FROM debian:trixie-slim
COPY FreeCAD_1.1.4.AppImage /opt/fc.AppImage
RUN chmod +x /opt/fc.AppImage && cd /opt && ./fc.AppImage --appimage-extract >/dev/null \
    && rm fc.AppImage && mv squashfs-root freecad && chmod -R a+rX /opt/freecad
ENV PATH=/opt/freecad/usr/bin:$PATH
# FreeCAD looks its home directory up in the user database, so the user must exist.
RUN useradd --uid 1000 --create-home tester && install -d -o tester -g tester /out
USER tester
RUN mkdir -p /home/tester/.local/share/FreeCAD/v1-1/Mod
WORKDIR /addon
CMD ["freecadcmd", "tests/freecad/run.py"]
