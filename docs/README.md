# HERE:O 문서 인덱스

작성일: 2026-05-11

`docs/` 폴더의 주요 문서를 빠르게 찾기 위한 인덱스다.

---

## Embedded / Device 운영 가이드

- [ESP 플래시 및 테스트 가이드](./esp-flash-test-guide.md)
  - `occupancy-node`, `fire-detection-node`의 빌드, 플래시, 모니터, 기본 검증 절차

---

## Device 통신 명세

- [Device-Device 통신 명세](./device-device-spec.md)
  - ESP occupancy node와 RPi edge gateway 사이의 UDP, 제어, CSI 통신 명세

- [Device-Server 통신 명세](./device-server-spec.md)
  - RPi, 화재 감지 노드, EC2, GPU 서버 사이의 MQTT, WebSocket, RabbitMQ 계약

---

## API / 데이터베이스 문서

- [API 명세](./api-spec.md)
- [DB 스키마 문서](./db-schema.md)
- [DB 스키마 DBML](./db-schema.dbml)
- [DB 스키마 SQL](./db-schema-mysql.sql)

---

## 설계 문서

- [최종 설계 문서](./final_Design_DOC.md)

---

## 부가 자료

- `postman/hereo-postman-collection.json`
  - API 테스트용 Postman 컬렉션
