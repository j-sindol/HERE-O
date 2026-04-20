#!/bin/bash
# EC2 초기 설정 스크립트 (Ubuntu 22.04 기준)
# 사용법: ssh -i <pem> ubuntu@<EC2_IP> "bash -s" < scripts/ec2-setup.sh

set -e

echo "=== Docker 설치 ==="
sudo apt-get update -y
sudo apt-get install -y ca-certificates curl gnupg

sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update -y
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

echo "=== ubuntu 유저를 docker 그룹에 추가 ==="
sudo usermod -aG docker ubuntu

echo "=== Docker 서비스 시작 ==="
sudo systemctl enable docker
sudo systemctl start docker

echo "=== GitLab Runner 설치 ==="
curl -L "https://packages.gitlab.com/install/repositories/runner/gitlab-runner/script.deb.sh" | sudo bash
sudo apt-get install -y gitlab-runner
sudo usermod -aG docker gitlab-runner

echo "=== 앱 디렉터리 생성 ==="
mkdir -p ~/app/nginx

echo "=== 스왑 2GB 생성 (저사양 EC2 대응) ==="
if [ ! -f /swapfile ]; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

echo "=== 방화벽 포트 안내 ==="
echo "EC2 보안 그룹에서 다음 포트를 열어주세요:"
echo "  - 22   (SSH)"
echo "  - 80   (HTTP, nginx)"

echo ""
echo "=== 설치 완료 ==="
echo ""
echo "=== 다음 단계 ==="
echo "1. gitlab-runner 등록:"
echo "   sudo gitlab-runner register --url <SSAFY_GITLAB_URL> --token <PROJECT_RUNNER_TOKEN>"
echo "   - executor: shell 선택"
echo "   - gitlab-runner 가 docker 명령 쓸 수 있는지 확인: sudo -u gitlab-runner docker ps"
echo ""
echo "2. 재로그인 후 'docker ps' 로 정상 동작 확인"
