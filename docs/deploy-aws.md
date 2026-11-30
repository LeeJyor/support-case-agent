# AWS 배포 가이드

EC2 한 대에 Docker Compose로 올리는 방법입니다. 시연이 끝나면 인스턴스를 중지해 비용을 줄입니다.

## 1단계: EC2 + Docker Compose

1. EC2 인스턴스 생성: Amazon Linux 2023, t3.small 이상, 스토리지 20GB
2. 보안 그룹: SSH(22)는 내 IP만 허용. 화면(8501)은 외부에 열지 않고 SSH 터널로 접속
3. Docker 설치
   ```bash
   sudo dnf install -y docker git
   sudo systemctl enable --now docker
   sudo usermod -aG docker ec2-user   # 재접속 후 적용
   # Docker Compose 플러그인은 Docker 공식 문서의 Linux 설치 절차를 따른다
   ```
4. 코드 받기와 실행
   ```bash
   git clone https://github.com/LeeJyor/support-case-agent.git && cd support-case-agent
   cp .env.example .env    # AI_PROVIDER 설정
   docker compose up --build -d
   ```
5. 내 PC에서 접속: `ssh -L 8501:localhost:8501 ec2-user@<EC2 공인 IP>` 후 http://localhost:8501

## 2단계: Bedrock으로 전환 (API 키 없이)

1. Bedrock 콘솔에서 사용할 리전의 Claude 모델 접근 권한을 활성화하고 모델 ID를 확인
2. EC2에 IAM 역할 연결. 권한은 Bedrock 모델 호출에 필요한 최소 범위만 부여
3. `.env` 수정
   ```
   AI_PROVIDER=bedrock
   AWS_REGION=<리전>
   BEDROCK_MODEL=<콘솔에서 확인한 모델 ID>
   ANTHROPIC_API_KEY=
   ```
4. `docker compose up -d` 로 재시작

API 키가 서버에 존재하지 않고, 호출 권한은 IAM 역할로 통제됩니다. 엔터프라이즈 고객이 가장 먼저 묻는
"키 관리와 데이터 경로"에 대한 답이 됩니다.

## 3단계 (선택): ECS Fargate

이미지를 ECR에 올리고 ECS 서비스로 배포합니다. 서버 관리 없는 운영 구조를 보여줄 때만 필요합니다.
