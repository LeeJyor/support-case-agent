FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# 컨테이너가 처음 뜰 때 합성 데이터가 없으면 만든다.
RUN python data/generate_cases.py
