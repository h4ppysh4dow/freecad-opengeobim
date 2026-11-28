# Unit tests of the FreeCAD-independent layers (same Python minor version as FreeCAD 1.1).
FROM python:3.11-slim
RUN pip install --no-cache-dir pytest==8.3.4
USER 1000:1000
WORKDIR /addon
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
