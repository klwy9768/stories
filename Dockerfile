FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

WORKDIR /app

# 白名单拷贝运行期文件（测试/探针/密钥/缓存由 .dockerignore 与 glob 双重排除）
COPY backend/*.py /app/
COPY backend/admin/ /app/admin/
COPY backend/miniapps/ /app/miniapps/

ARG PIP_INDEX_URL=https://pypi.org/simple
# imageio-ffmpeg 自带静态 ffmpeg（0.7.0 wheel 约 28MB，比 apt 安装快/小），
# 用于把 App 上传的 m4a/aac 等语音转成 DeepSeek 语音识别要求的 16-bit PCM WAV
RUN pip install --no-cache-dir --index-url "${PIP_INDEX_URL}" \
    fastapi==0.168.5 \
    starlette==1.11.2 \
    uvicorn==0.58.0 \
    pydantic==2.14.4 \
    python-multipart==0.0.37 \
    opencc-python-reimplemented==0.1.7 \
    numpy==2.5.5 \
    imageio-ffmpeg==0.7.0 \
    && ln -sf "$(python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')" /usr/local/bin/ffmpeg

# 非 root 运行（宿主机挂载的数据目录需 chown 10001:10001）
RUN groupadd --gid 10001 stories \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin stories \
    && mkdir -p /app/data \
    && chown -R 10001:10001 /app

USER 10001:10001
ENV STORIES_DATA_DIR=/app/data
ENV TZ=Asia/Shanghai
ENV PYTHONUNBUFFERED=1

EXPOSE 8001

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log", "--forwarded-allow-ips=127.0.0.1"]
