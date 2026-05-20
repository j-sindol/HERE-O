--
-- PostgreSQL database dump
--

\restrict dTo6gea2GJXmyIdNpTQaH0c52N3jbILSyRbGBEWHKiVuvXLpa1linNrJafytf49

-- Dumped from database version 16.13
-- Dumped by pg_dump version 16.13

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;


--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION pg_trgm IS 'text similarity measurement and index searching based on trigrams';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: baseline; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.baseline (
    baseline_id bigint NOT NULL,
    home_id character varying(50) NOT NULL,
    baseline_version integer NOT NULL,
    session_id uuid NOT NULL,
    trigger_reason character varying(30) NOT NULL,
    status character varying(20) NOT NULL,
    n_links integer NOT NULL,
    n_subcarriers integer NOT NULL,
    n_modes integer NOT NULL,
    variance_explained numeric(6,4),
    baseline_eigenvalue_count integer,
    mongo_doc_id character varying(100),
    calibrated_at timestamp with time zone,
    triggered_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT baseline_status_check CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('SUPERSEDED'::character varying)::text, ('FAILED'::character varying)::text]))),
    CONSTRAINT baseline_trigger_reason_check CHECK (((trigger_reason)::text = ANY (ARRAY[('INSTALL'::character varying)::text, ('MANUAL_RECALIBRATION'::character varying)::text])))
);


--
-- Name: baseline_baseline_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.baseline_baseline_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: baseline_baseline_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.baseline_baseline_id_seq OWNED BY public.baseline.baseline_id;


--
-- Name: building; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.building (
    building_id bigint NOT NULL,
    name character varying(200) NOT NULL,
    address character varying(500) NOT NULL,
    floor_count integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at timestamp with time zone,
    CONSTRAINT building_floor_count_check CHECK ((floor_count > 0))
);


--
-- Name: building_building_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.building_building_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: building_building_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.building_building_id_seq OWNED BY public.building.building_id;


--
-- Name: esp_node; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.esp_node (
    home_id character varying(50) NOT NULL,
    esp_num integer NOT NULL,
    x numeric(10,4) NOT NULL,
    y numeric(10,4) NOT NULL,
    registered_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen_at timestamp with time zone
);


--
-- Name: fire_sensor; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fire_sensor (
    serial_number character varying(100) NOT NULL,
    home_id character varying(50) NOT NULL,
    registered_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen_at timestamp with time zone
);


--
-- Name: floor; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.floor (
    building_id bigint NOT NULL,
    floor_number integer NOT NULL,
    floor_plan_id bigint,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: floor_plan; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.floor_plan (
    floor_plan_id bigint NOT NULL,
    building_id bigint NOT NULL,
    category character varying(10) NOT NULL,
    type_code character varying(20) NOT NULL,
    s3_image_key character varying(500) NOT NULL,
    mongo_doc_id character varying(100),
    ocr_status character varying(30) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT floor_plan_category_check CHECK (((category)::text = ANY (ARRAY[('FLOOR'::character varying)::text, ('HOME'::character varying)::text]))),
    CONSTRAINT floor_plan_ocr_status_check CHECK (((ocr_status)::text = ANY (ARRAY[('PENDING_UPLOAD'::character varying)::text, ('PROCESSING'::character varying)::text, ('DONE'::character varying)::text, ('FAILED'::character varying)::text])))
);


--
-- Name: floor_plan_floor_plan_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.floor_plan_floor_plan_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: floor_plan_floor_plan_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.floor_plan_floor_plan_id_seq OWNED BY public.floor_plan.floor_plan_id;


--
-- Name: flyway_schema_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.flyway_schema_history (
    installed_rank integer NOT NULL,
    version character varying(50),
    description character varying(200) NOT NULL,
    type character varying(20) NOT NULL,
    script character varying(1000) NOT NULL,
    checksum integer,
    installed_by character varying(100) NOT NULL,
    installed_on timestamp without time zone DEFAULT now() NOT NULL,
    execution_time integer NOT NULL,
    success boolean NOT NULL
);


--
-- Name: home; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.home (
    home_id character varying(50) NOT NULL,
    building_id bigint NOT NULL,
    floor_number integer NOT NULL,
    home_seq integer NOT NULL,
    home_number character varying(20) NOT NULL,
    home_plan_id bigint,
    floor_plan_zone_id character varying(50),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at timestamp with time zone
);


--
-- Name: incident; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident (
    incident_id bigint NOT NULL,
    building_id bigint NOT NULL,
    origin_home_id character varying(50) NOT NULL,
    mode character varying(20) NOT NULL,
    status character varying(20) NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    ended_at timestamp with time zone,
    ended_by character varying(100),
    signal_loss boolean DEFAULT false NOT NULL,
    CONSTRAINT incident_mode_check CHECK (((mode)::text = ANY (ARRAY[('FIRE'::character varying)::text, ('RESCUE'::character varying)::text]))),
    CONSTRAINT incident_status_check CHECK (((status)::text = ANY (ARRAY[('ACTIVE'::character varying)::text, ('CLOSED'::character varying)::text])))
);


--
-- Name: incident_incident_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_incident_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_incident_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_incident_id_seq OWNED BY public.incident.incident_id;


--
-- Name: incident_occupancy_snapshot; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_occupancy_snapshot (
    snapshot_id bigint NOT NULL,
    incident_id bigint NOT NULL,
    home_id character varying(50) NOT NULL,
    snapshot_at timestamp with time zone NOT NULL,
    person_count integer NOT NULL,
    vital_status character varying(20) NOT NULL,
    person_positions jsonb NOT NULL,
    alive_node_esp_nums integer[] NOT NULL,
    CONSTRAINT incident_occupancy_snapshot_vital_status_check CHECK (((vital_status)::text = ANY (ARRAY[('STABLE'::character varying)::text, ('WEAK'::character varying)::text, ('NONE'::character varying)::text, ('UNKNOWN'::character varying)::text])))
);


--
-- Name: incident_occupancy_snapshot_snapshot_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.incident_occupancy_snapshot_snapshot_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: incident_occupancy_snapshot_snapshot_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.incident_occupancy_snapshot_snapshot_id_seq OWNED BY public.incident_occupancy_snapshot.snapshot_id;


--
-- Name: rpi_device; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rpi_device (
    rpi_device_id character varying(100) NOT NULL,
    home_id character varying(50) NOT NULL,
    registered_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen_at timestamp with time zone
);


--
-- Name: baseline baseline_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.baseline ALTER COLUMN baseline_id SET DEFAULT nextval('public.baseline_baseline_id_seq'::regclass);


--
-- Name: building building_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.building ALTER COLUMN building_id SET DEFAULT nextval('public.building_building_id_seq'::regclass);


--
-- Name: floor_plan floor_plan_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor_plan ALTER COLUMN floor_plan_id SET DEFAULT nextval('public.floor_plan_floor_plan_id_seq'::regclass);


--
-- Name: incident incident_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident ALTER COLUMN incident_id SET DEFAULT nextval('public.incident_incident_id_seq'::regclass);


--
-- Name: incident_occupancy_snapshot snapshot_id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_occupancy_snapshot ALTER COLUMN snapshot_id SET DEFAULT nextval('public.incident_occupancy_snapshot_snapshot_id_seq'::regclass);


--
-- Data for Name: baseline; Type: TABLE DATA; Schema: public; Owner: -
--



--
-- Data for Name: building; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.building VALUES (55, 'ㅎㅇ123', '1234', 5, '2026-05-11 01:18:22.562887+00', '2026-05-20 11:51:19.968052+00');
INSERT INTO public.building VALUES (207, '싸피아파트 101동', '서울특별시 강남구 테헤란로 53', 3, '2026-05-18 08:46:13.777428+00', NULL);
INSERT INTO public.building VALUES (208, '멀티캠퍼스 역삼', '서울특별시 강남구 테헤란로 212', 8, '2026-05-20 11:11:02.059478+00', NULL);
INSERT INTO public.building VALUES (5, '한강 아파트 1단지', '서울시 강남구', 4, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.building VALUES (8, '서초 주상복합 4단지', '서울시 용산구', 7, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.building VALUES (10, '용산 아파트 6단지', '서울시 성동구', 9, '2026-05-09 18:21:24.019543+00', NULL);


--
-- Data for Name: esp_node; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.esp_node VALUES ('B5F2H1', 1, 1.4115, 8.9919, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H1', 2, 2.7279, 5.5132, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H1', 3, 5.3881, 8.7009, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H1', 1, 1.5254, 7.2853, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H1', 2, 8.3225, 2.0013, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H1', 3, 1.0358, 7.9623, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H1', 1, 1.1412, 6.8228, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H1', 2, 8.8524, 1.7460, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H1', 3, 8.8372, 2.4178, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H1', 1, 7.2311, 3.8426, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H1', 2, 2.2974, 8.1106, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H1', 3, 5.3163, 7.9876, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H1', 1, 1.0500, 5.6285, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H1', 2, 5.8698, 4.8157, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H1', 3, 2.2025, 8.3648, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H1', 1, 1.2733, 6.4876, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H1', 2, 4.1637, 5.9230, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H1', 3, 1.5765, 6.0536, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H1', 1, 4.4192, 1.7495, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H1', 2, 7.1698, 5.9404, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H1', 3, 2.7214, 6.0208, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H1', 1, 4.8593, 7.3866, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H1', 2, 1.5388, 5.8643, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H1', 3, 8.5516, 4.2602, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H1', 1, 6.6985, 4.8954, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H1', 2, 3.2112, 2.7476, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H1', 3, 1.6294, 1.3387, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H1', 1, 8.9446, 6.3054, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H1', 2, 8.9779, 3.2178, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H1', 3, 7.2868, 4.9952, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H1', 1, 3.4915, 2.0001, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H1', 2, 8.8666, 1.3896, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H1', 3, 2.2273, 2.2050, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H1', 1, 5.8596, 1.8809, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H1', 2, 4.4504, 2.6241, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H1', 3, 2.3167, 5.6060, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H1', 1, 3.6721, 8.4094, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H1', 2, 6.2796, 3.9441, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H1', 3, 3.3763, 5.1062, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H1', 1, 1.8292, 6.0826, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H1', 2, 6.4276, 7.6417, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H1', 3, 6.8069, 1.6351, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H1', 1, 8.3951, 4.3686, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H1', 2, 3.7796, 2.9953, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H1', 3, 1.8015, 3.8534, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H1', 1, 3.0104, 7.8240, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H1', 2, 7.2684, 3.8540, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H1', 3, 6.3868, 8.4914, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H1', 1, 8.5512, 6.6238, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H1', 2, 5.0323, 2.1322, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H1', 3, 2.0516, 3.0563, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H1', 1, 3.6536, 7.7444, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H1', 2, 4.1913, 3.2660, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H1', 3, 5.2168, 1.6349, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F1H2', 1, 3.2751, 6.7103, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F1H2', 2, 2.7428, 6.7099, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F1H2', 3, 4.6221, 7.6756, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H2', 1, 2.2710, 7.6774, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H2', 2, 4.7566, 2.0490, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H2', 3, 3.6851, 8.1842, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H2', 1, 2.5655, 7.9867, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H2', 2, 2.5894, 1.7864, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H2', 3, 8.8877, 5.6087, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H2', 1, 5.0894, 3.5520, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H2', 2, 8.0531, 3.2464, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H2', 3, 4.8139, 8.3779, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H2', 1, 3.2812, 5.6975, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H2', 2, 5.3194, 7.7615, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H2', 3, 8.5621, 2.7459, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H2', 1, 5.4429, 2.3359, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H2', 2, 7.1230, 7.9888, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H2', 3, 1.5478, 1.0741, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H2', 1, 8.0788, 4.7992, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H2', 2, 2.8509, 2.0422, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H2', 3, 5.3517, 5.7089, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H2', 1, 7.2183, 7.9829, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H2', 2, 2.2887, 1.8944, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H2', 3, 2.4339, 6.0741, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H2', 1, 1.5927, 8.6508, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H2', 2, 1.8643, 5.5446, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H2', 3, 8.6859, 5.4633, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H2', 1, 8.2437, 6.3700, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H2', 2, 4.9400, 1.2650, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H2', 3, 7.9824, 5.0275, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H2', 1, 3.4648, 2.8819, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H2', 2, 4.6459, 8.1254, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H2', 3, 3.4083, 1.0347, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H2', 1, 3.5407, 6.7220, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H2', 2, 5.8922, 8.0478, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H2', 3, 4.8278, 4.7833, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H2', 1, 4.0551, 8.5608, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H2', 2, 6.8896, 7.6803, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H2', 3, 6.3957, 3.0943, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H2', 1, 5.9805, 5.0431, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H2', 2, 7.5677, 6.1967, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H2', 3, 7.7505, 1.8928, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H2', 1, 2.7376, 5.9724, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H2', 2, 1.2745, 4.8424, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H2', 3, 2.9994, 6.1685, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H2', 1, 8.3634, 4.5128, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H2', 2, 5.2494, 5.6653, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H2', 3, 4.7496, 2.2621, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H2', 1, 2.0773, 5.0737, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H2', 2, 4.6758, 7.7178, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H2', 3, 2.6332, 7.0034, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H2', 1, 6.8682, 7.4554, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H2', 2, 2.4559, 2.8944, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H2', 3, 7.1282, 1.2047, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H2', 1, 6.8617, 5.4473, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H2', 2, 6.9421, 8.5101, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H2', 3, 7.2850, 5.4170, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F1H3', 1, 2.2873, 3.5229, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F1H3', 2, 7.2354, 4.0970, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F1H3', 3, 5.8495, 8.5118, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H3', 1, 2.6408, 8.1032, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H3', 2, 2.9475, 3.6564, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F2H3', 3, 7.3894, 7.8175, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H3', 1, 8.6101, 7.2688, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H3', 2, 8.2210, 8.5860, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F4H3', 3, 7.4647, 5.8859, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H3', 1, 8.1463, 1.5753, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H3', 2, 4.2269, 3.2399, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F1H3', 3, 5.5744, 7.1018, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H3', 1, 7.7697, 6.1072, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H3', 2, 1.9968, 1.3488, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F2H3', 3, 4.5158, 5.9295, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H3', 1, 1.2524, 1.2190, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H3', 2, 5.6551, 7.2950, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F3H3', 3, 5.4085, 3.6483, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H3', 1, 5.3048, 1.9773, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H3', 2, 1.8622, 1.2353, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F4H3', 3, 3.7962, 6.0467, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H3', 1, 6.0857, 5.8011, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H3', 2, 6.8279, 7.9993, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F5H3', 3, 4.5536, 3.5648, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H3', 1, 6.1356, 6.2751, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H3', 2, 3.8288, 8.2438, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F6H3', 3, 5.3156, 2.5741, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H3', 1, 2.6988, 3.4290, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H3', 2, 3.6280, 6.8478, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B8F7H3', 3, 6.0534, 3.5853, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H3', 1, 8.5510, 1.5881, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H3', 2, 2.0454, 5.5751, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F1H3', 3, 7.0425, 7.2507, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H3', 1, 6.0925, 8.4251, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H3', 2, 6.9101, 1.7950, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F2H3', 3, 1.2616, 5.5697, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H3', 1, 7.2767, 5.6953, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H3', 2, 1.3192, 4.2030, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F3H3', 3, 8.3862, 3.7004, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H3', 1, 1.7446, 1.4360, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H3', 2, 4.6827, 8.9546, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F4H3', 3, 1.3979, 1.0687, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H3', 1, 6.6991, 1.3019, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H3', 2, 3.8167, 3.7555, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F5H3', 3, 6.4437, 5.2323, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H3', 1, 4.2545, 7.3910, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H3', 2, 5.7837, 5.9615, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F6H3', 3, 1.9468, 4.3747, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H3', 1, 7.0431, 3.6733, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H3', 2, 7.3997, 7.6064, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F7H3', 3, 6.5250, 8.6440, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H3', 1, 1.9325, 2.8840, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H3', 2, 2.6706, 7.4474, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F8H3', 3, 8.0021, 7.7380, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H3', 1, 5.7283, 1.4575, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H3', 2, 7.9170, 8.1823, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B10F9H3', 3, 7.4899, 5.6244, '2026-05-09 18:21:24.019543+00', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F3H1', 1, 0.3237, 0.4191, '2026-05-11 00:48:17.085947+00', '2026-05-18 14:18:59.199533+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F3H1', 2, 0.6378, 0.2367, '2026-05-11 00:48:17.089411+00', '2026-05-18 14:18:59.199533+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F3H1', 3, 0.7661, 0.6830, '2026-05-11 00:48:17.090131+00', '2026-05-18 14:18:59.199533+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F3H1', 4, 0.5929, 0.8128, '2026-05-11 00:48:17.090818+00', '2026-05-18 14:18:59.199533+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F3H1', 5, 0.4327, 0.6457, '2026-05-11 00:48:17.091436+00', '2026-05-18 14:18:59.199533+00', NULL);
INSERT INTO public.esp_node VALUES ('B5F3H1', 6, 0.6667, 0.3642, '2026-05-11 00:48:17.092185+00', '2026-05-18 14:18:59.199533+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 1, 0.4630, 0.6930, '2026-05-19 11:13:40.229309+00', '2026-05-19 11:13:40.229326+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 2, 0.7360, 0.1540, '2026-05-19 11:13:40.232446+00', '2026-05-19 11:13:40.232461+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 3, 0.4240, 0.1470, '2026-05-19 11:13:40.233356+00', '2026-05-19 11:13:40.233367+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 4, 0.2400, 0.2700, '2026-05-19 11:13:40.234196+00', '2026-05-19 11:13:40.234207+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 5, 0.7950, 0.4170, '2026-05-19 11:13:40.235023+00', '2026-05-19 11:13:40.235034+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 6, 0.8030, 0.7840, '2026-05-19 11:13:40.235876+00', '2026-05-19 11:13:40.235887+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-207-0201', 7, 0.6630, 0.8700, '2026-05-19 11:13:40.236624+00', '2026-05-19 11:13:40.236635+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 1, 0.9720, 0.5150, '2026-05-20 11:38:01.469581+00', '2026-05-20 11:38:01.469594+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 2, 0.8050, 0.9710, '2026-05-20 11:38:01.470956+00', '2026-05-20 11:38:01.470965+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 3, 0.5390, 0.9580, '2026-05-20 11:38:01.471717+00', '2026-05-20 11:38:01.471726+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 4, 0.2290, 0.9490, '2026-05-20 11:38:01.472529+00', '2026-05-20 11:38:01.472538+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 5, 0.0200, 0.5200, '2026-05-20 11:38:01.473265+00', '2026-05-20 11:38:01.473273+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 6, 0.2300, 0.1250, '2026-05-20 11:38:01.474195+00', '2026-05-20 11:38:01.474205+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 7, 0.5360, 0.0980, '2026-05-20 11:38:01.474904+00', '2026-05-20 11:38:01.474912+00', NULL);
INSERT INTO public.esp_node VALUES ('HOME-208-0803', 8, 0.7890, 0.0660, '2026-05-20 11:38:01.475474+00', '2026-05-20 11:38:01.475481+00', NULL);


--
-- Data for Name: fire_sensor; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.fire_sensor VALUES ('FS-B5F2H1', 'B5F2H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:05:26.764847+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F3H1', 'B5F3H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:24:32.20597+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F4H1', 'B5F4H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:00:34.656618+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F1H1', 'B8F1H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:20:06.506813+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F2H1', 'B8F2H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:22:39.300895+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F3H1', 'B8F3H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:21:26.951322+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F4H1', 'B8F4H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:22:09.822795+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F5H1', 'B8F5H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:43:07.963219+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F6H1', 'B8F6H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:52:13.071357+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F7H1', 'B8F7H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:33:23.460381+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F1H1', 'B10F1H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:14:53.577188+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F2H1', 'B10F2H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:44:12.860964+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F3H1', 'B10F3H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:20:42.300465+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F4H1', 'B10F4H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:22:09.372948+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F5H1', 'B10F5H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:03:16.135578+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F6H1', 'B10F6H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:32:16.834388+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F7H1', 'B10F7H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:59:15.692872+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F8H1', 'B10F8H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:42:17.353453+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F9H1', 'B10F9H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:02:02.233213+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F1H2', 'B5F1H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:34:09.466607+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F2H2', 'B5F2H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:40:55.455542+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F3H2', 'B5F3H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:29:54.533731+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F4H2', 'B5F4H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:22:49.414619+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F1H2', 'B8F1H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:56:21.541468+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F2H2', 'B8F2H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:28:26.129596+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F3H2', 'B8F3H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:41:17.14111+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F4H2', 'B8F4H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:35:39.92092+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F5H2', 'B8F5H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:16:59.936478+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F6H2', 'B8F6H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:57:41.041523+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F7H2', 'B8F7H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:11:32.090909+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F1H2', 'B10F1H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:12:01.920291+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F2H2', 'B10F2H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:58:58.201134+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F3H2', 'B10F3H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:36:50.487712+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F4H2', 'B10F4H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:20:42.621268+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F5H2', 'B10F5H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:39:19.429677+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F6H2', 'B10F6H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:15:04.102381+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F7H2', 'B10F7H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:02:29.724158+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F8H2', 'B10F8H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:52:19.857691+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F9H2', 'B10F9H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:36:01.417879+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F1H3', 'B5F1H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:24:13.49358+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F2H3', 'B5F2H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:51:47.788349+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F3H3', 'B5F3H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:04:49.337729+00');
INSERT INTO public.fire_sensor VALUES ('FS-B5F4H3', 'B5F4H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:16:01.371783+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F1H3', 'B8F1H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:49:24.865483+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F2H3', 'B8F2H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:29:00.542797+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F3H3', 'B8F3H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:00:32.445669+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F4H3', 'B8F4H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:26:19.56086+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F5H3', 'B8F5H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:52:22.890099+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F6H3', 'B8F6H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:14:28.803591+00');
INSERT INTO public.fire_sensor VALUES ('FS-B8F7H3', 'B8F7H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:26:10.151699+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F1H3', 'B10F1H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:46:57.297388+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F2H3', 'B10F2H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:34:05.526818+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F3H3', 'B10F3H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:48:20.698626+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F4H3', 'B10F4H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:58:12.264262+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F5H3', 'B10F5H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:01:15.899496+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F6H3', 'B10F6H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:05:54.522211+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F7H3', 'B10F7H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:30:26.896317+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F8H3', 'B10F8H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:42:58.616183+00');
INSERT INTO public.fire_sensor VALUES ('FS-B10F9H3', 'B10F9H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:37:10.208711+00');
INSERT INTO public.fire_sensor VALUES ('FS-A072-B163-CD40', 'HOME-208-0104', '2026-05-20 11:56:10.018568+00', NULL);
INSERT INTO public.fire_sensor VALUES ('FS-A072-B163-CD42', 'HOME-208-0203', '2026-05-20 11:57:57.360903+00', NULL);
INSERT INTO public.fire_sensor VALUES ('FS-E83D-C182-29C4', 'HOME-208-0803', '2026-05-20 11:43:35.566172+00', '1970-01-01 03:21:25+00');


--
-- Data for Name: floor; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.floor VALUES (5, 1, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (5, 2, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 1, 44, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 2, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 3, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 4, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 5, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 6, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (8, 7, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 4, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 8, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 9, NULL, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (5, 4, 9, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (5, 3, 9, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 2, 47, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 6, 50, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 7, 51, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 5, 53, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (10, 1, 54, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (55, 2, 12, '2026-05-11 01:18:22.592274+00');
INSERT INTO public.floor VALUES (55, 3, NULL, '2026-05-11 01:18:22.592787+00');
INSERT INTO public.floor VALUES (55, 4, NULL, '2026-05-11 01:18:22.593405+00');
INSERT INTO public.floor VALUES (55, 5, NULL, '2026-05-11 01:18:22.593975+00');
INSERT INTO public.floor VALUES (55, 1, 11, '2026-05-11 01:18:22.591224+00');
INSERT INTO public.floor VALUES (207, 3, 38, '2026-05-18 08:46:13.814241+00');
INSERT INTO public.floor VALUES (207, 2, 39, '2026-05-18 08:46:13.813737+00');
INSERT INTO public.floor VALUES (208, 4, NULL, '2026-05-20 11:11:02.124128+00');
INSERT INTO public.floor VALUES (208, 8, 42, '2026-05-20 11:11:02.126339+00');
INSERT INTO public.floor VALUES (207, 1, 33, '2026-05-18 08:46:13.812124+00');
INSERT INTO public.floor VALUES (10, 3, 52, '2026-05-09 18:21:24.019543+00');
INSERT INTO public.floor VALUES (208, 1, 55, '2026-05-20 11:11:02.117773+00');
INSERT INTO public.floor VALUES (208, 2, 56, '2026-05-20 11:11:02.122844+00');
INSERT INTO public.floor VALUES (208, 3, 57, '2026-05-20 11:11:02.123473+00');
INSERT INTO public.floor VALUES (208, 5, 58, '2026-05-20 11:11:02.124685+00');
INSERT INTO public.floor VALUES (208, 6, 59, '2026-05-20 11:11:02.125365+00');
INSERT INTO public.floor VALUES (208, 7, 60, '2026-05-20 11:11:02.125881+00');


--
-- Data for Name: floor_plan; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.floor_plan VALUES (9, 5, 'FLOOR', 'A', 'floor_plans/9/plan.png', '6a01269d4073cdfb8c7fe52d', 'DONE', '2026-05-11 00:35:11.522874+00', '2026-05-19 08:32:35.99159+00');
INSERT INTO public.floor_plan VALUES (48, 10, 'FLOOR', '3F', 'floor_plans/48/plan.png', '6a0dbeed4073cdfb8c855204', 'DONE', '2026-05-20 14:01:58.865091+00', '2026-05-20 14:02:21.072021+00');
INSERT INTO public.floor_plan VALUES (57, 208, 'FLOOR', '3F', 'floor_plans/57/plan.png', '6a0dc7544073cdfb8c855728', 'DONE', '2026-05-20 14:37:57.740934+00', '2026-05-20 14:38:12.019459+00');
INSERT INTO public.floor_plan VALUES (10, 5, 'HOME', 'A', 'floor_plans/10/plan.png', '6a01269d4073cdfb8c7fe531', 'DONE', '2026-05-11 00:38:44.236175+00', '2026-05-11 00:45:17.829748+00');
INSERT INTO public.floor_plan VALUES (25, 207, 'FLOOR', '1F', 'floor_plans/25/plan.png', '6a0ad1e94073cdfb8c83dfb9', 'DONE', '2026-05-18 08:46:31.700629+00', '2026-05-18 08:46:33.716023+00');
INSERT INTO public.floor_plan VALUES (11, 55, 'FLOOR', '1F', 'floor_plans/11/plan.png', '6a013b884073cdfb8c7fedfa', 'DONE', '2026-05-11 02:14:20.248099+00', '2026-05-11 02:14:32.062682+00');
INSERT INTO public.floor_plan VALUES (12, 55, 'FLOOR', '2F', 'floor_plans/12/plan.png', '6a015d714073cdfb8c7ffbf2', 'DONE', '2026-05-11 04:39:06.484838+00', '2026-05-11 04:39:13.243298+00');
INSERT INTO public.floor_plan VALUES (42, 208, 'FLOOR', '8F', 'floor_plans/42/plan.png', '6a0d96ec4073cdfb8c853ef6', 'DONE', '2026-05-20 11:11:23.856365+00', '2026-05-20 11:11:40.027098+00');
INSERT INTO public.floor_plan VALUES (26, 207, 'FLOOR', '2F', 'floor_plans/26/plan.png', '6a0ad2e64073cdfb8c83e031', 'DONE', '2026-05-18 08:50:19.65181+00', '2026-05-18 08:50:46.257823+00');
INSERT INTO public.floor_plan VALUES (13, 55, 'HOME', 'ATP', 'floor_plans/13/plan.png', '6a015efd4073cdfb8c7ffc98', 'DONE', '2026-05-11 04:45:42.648707+00', '2026-05-11 04:45:49.237423+00');
INSERT INTO public.floor_plan VALUES (35, 207, 'FLOOR', 'TEST5', 'floor_plans/35/plan.png', '6a0c33df4073cdfb8c8476c5', 'DONE', '2026-05-19 09:56:32.116949+00', '2026-05-19 09:56:47.366978+00');
INSERT INTO public.floor_plan VALUES (27, 207, 'FLOOR', '3F', 'floor_plans/27/plan.png', '6a0ad40d4073cdfb8c83e0b2', 'DONE', '2026-05-18 08:55:36.166132+00', '2026-05-18 08:55:41.470639+00');
INSERT INTO public.floor_plan VALUES (14, 55, 'FLOOR', '3F', 'floor_plans/14/plan.png', '6a0193da4073cdfb8c8012c3', 'DONE', '2026-05-11 05:05:17.04205+00', '2026-05-11 08:31:22.445027+00');
INSERT INTO public.floor_plan VALUES (15, 55, 'HOME', 'A', 'floor_plans/15/plan.png', '6a0193da4073cdfb8c8012c5', 'DONE', '2026-05-11 05:07:04.832163+00', '2026-05-11 08:31:22.727728+00');
INSERT INTO public.floor_plan VALUES (49, 10, 'FLOOR', '5F', 'floor_plans/49/plan.png', '6a0dbef74073cdfb8c85520e', 'DONE', '2026-05-20 14:02:16.819276+00', '2026-05-20 14:02:31.956469+00');
INSERT INTO public.floor_plan VALUES (28, 207, 'FLOOR', '4F', 'floor_plans/28/plan.png', '6a0ad4e84073cdfb8c83e113', 'DONE', '2026-05-18 08:59:15.479747+00', '2026-05-18 08:59:20.435993+00');
INSERT INTO public.floor_plan VALUES (43, 208, 'HOME', '쪽방', 'floor_plans/43/plan.png', NULL, 'DONE', '2026-05-20 11:12:02.762657+00', '2026-05-20 11:12:02.887021+00');
INSERT INTO public.floor_plan VALUES (36, 207, 'FLOOR', 'T1', 'floor_plans/36/plan.png', '6a0c45664073cdfb8c848103', 'DONE', '2026-05-19 11:11:19.38861+00', '2026-05-19 11:11:34.452403+00');
INSERT INTO public.floor_plan VALUES (50, 10, 'FLOOR', '6F', 'floor_plans/50/plan.png', '6a0dbf084073cdfb8c85521d', 'DONE', '2026-05-20 14:02:22.285398+00', '2026-05-20 14:02:48.159467+00');
INSERT INTO public.floor_plan VALUES (29, 207, 'HOME', 'ATYPE', 'floor_plans/29/plan.png', '6a0ad50e4073cdfb8c83e128', 'DONE', '2026-05-18 08:59:57.768895+00', '2026-05-18 08:59:58.362961+00');
INSERT INTO public.floor_plan VALUES (51, 10, 'FLOOR', '7F', 'floor_plans/51/plan.png', '6a0dbf0e4073cdfb8c855225', 'DONE', '2026-05-20 14:02:31.106292+00', '2026-05-20 14:02:54.550957+00');
INSERT INTO public.floor_plan VALUES (58, 208, 'FLOOR', '5F', 'floor_plans/58/plan.png', '6a0dc7794073cdfb8c855744', 'DONE', '2026-05-20 14:38:40.573129+00', '2026-05-20 14:38:49.749152+00');
INSERT INTO public.floor_plan VALUES (52, 10, 'FLOOR', '3FN', 'floor_plans/52/plan.png', '6a0dc4c54073cdfb8c85557b', 'DONE', '2026-05-20 14:27:05.361293+00', '2026-05-20 14:27:17.009792+00');
INSERT INTO public.floor_plan VALUES (37, 207, 'FLOOR', 'T2', 'floor_plans/37/plan.png', '6a0c45994073cdfb8c84812b', 'DONE', '2026-05-19 11:12:22.405652+00', '2026-05-19 11:12:25.495659+00');
INSERT INTO public.floor_plan VALUES (31, 207, 'FLOOR', 'TEST1', 'floor_plans/31/plan.png', '6a0bf0934073cdfb8c845690', 'DONE', '2026-05-19 05:09:37.762719+00', '2026-05-19 05:09:39.967358+00');
INSERT INTO public.floor_plan VALUES (32, 207, 'FLOOR', 'TEST2', 'floor_plans/32/plan.png', '6a0bf0c94073cdfb8c8456a9', 'DONE', '2026-05-19 05:10:20.722731+00', '2026-05-19 05:10:33.902871+00');
INSERT INTO public.floor_plan VALUES (44, 8, 'FLOOR', 'A', 'floor_plans/44/plan.png', '6a0da71b4073cdfb8c85468f', 'DONE', '2026-05-20 12:20:38.60823+00', '2026-05-20 12:20:43.144945+00');
INSERT INTO public.floor_plan VALUES (38, 207, 'FLOOR', 'A', 'floor_plans/38/plan.png', '6a0d0c1b4073cdfb8c84f3e9', 'DONE', '2026-05-20 01:19:08.029882+00', '2026-05-20 01:19:23.907354+00');
INSERT INTO public.floor_plan VALUES (33, 207, 'FLOOR', 'TEST3', 'floor_plans/33/plan.png', '6a0c1f244073cdfb8c846c0d', 'DONE', '2026-05-19 08:28:05.722102+00', '2026-05-19 08:28:20.24104+00');
INSERT INTO public.floor_plan VALUES (45, 8, 'HOME', 'A', 'floor_plans/45/plan.png', NULL, 'DONE', '2026-05-20 12:20:56.604825+00', '2026-05-20 12:21:03.52675+00');
INSERT INTO public.floor_plan VALUES (39, 207, 'FLOOR', 'B', 'floor_plans/39/plan.png', '6a0d0c4c4073cdfb8c84f408', 'DONE', '2026-05-20 01:20:08.874388+00', '2026-05-20 01:20:12.413206+00');
INSERT INTO public.floor_plan VALUES (53, 10, 'FLOOR', '5FN', 'floor_plans/53/plan.png', '6a0dc4e64073cdfb8c855592', 'DONE', '2026-05-20 14:27:38.713429+00', '2026-05-20 14:27:50.018697+00');
INSERT INTO public.floor_plan VALUES (59, 208, 'FLOOR', '6F', 'floor_plans/59/plan.png', '6a0dc7904073cdfb8c85575b', 'DONE', '2026-05-20 14:39:02.56504+00', '2026-05-20 14:39:12.082874+00');
INSERT INTO public.floor_plan VALUES (46, 10, 'FLOOR', '1F', 'floor_plans/46/plan.png', '6a0dbec34073cdfb8c8551e5', 'DONE', '2026-05-20 14:01:36.837357+00', '2026-05-20 14:01:39.641229+00');
INSERT INTO public.floor_plan VALUES (54, 10, 'FLOOR', '1FN', 'floor_plans/54/plan.png', '6a0dc62d4073cdfb8c855662', 'DONE', '2026-05-20 14:33:15.710089+00', '2026-05-20 14:33:17.754922+00');
INSERT INTO public.floor_plan VALUES (47, 10, 'FLOOR', '2F', 'floor_plans/47/plan.png', '6a0dbedf4073cdfb8c8551fa', 'DONE', '2026-05-20 14:01:53.582937+00', '2026-05-20 14:02:07.757187+00');
INSERT INTO public.floor_plan VALUES (60, 208, 'FLOOR', '7F', 'floor_plans/60/plan.png', '6a0dc7b34073cdfb8c855777', 'DONE', '2026-05-20 14:39:41.740233+00', '2026-05-20 14:39:47.406199+00');
INSERT INTO public.floor_plan VALUES (55, 208, 'FLOOR', '1F', 'floor_plans/55/plan.png', '6a0dc67e4073cdfb8c85569b', 'DONE', '2026-05-20 14:34:37.117364+00', '2026-05-20 14:34:38.153903+00');
INSERT INTO public.floor_plan VALUES (56, 208, 'FLOOR', '2F', 'floor_plans/56/plan.png', '6a0dc73c4073cdfb8c855710', 'DONE', '2026-05-20 14:37:35.367189+00', '2026-05-20 14:37:48.139888+00');


--
-- Data for Name: flyway_schema_history; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.flyway_schema_history VALUES (1, '1', 'init', 'SQL', 'V1__init.sql', 25250487, 'hereo', '2026-04-30 01:11:37.863741', 206, true);
INSERT INTO public.flyway_schema_history VALUES (2, '2', 'remove building code and change esp pk', 'SQL', 'V2__remove_building_code_and_change_esp_pk.sql', 645900741, 'hereo', '2026-05-04 00:34:11.76141', 34, true);
INSERT INTO public.flyway_schema_history VALUES (3, '3', 'partial unique active incident', 'SQL', 'V3__partial_unique_active_incident.sql', 2085044041, 'hereo', '2026-05-04 02:11:11.273338', 29, true);
INSERT INTO public.flyway_schema_history VALUES (4, '4', 'partial unique active baseline', 'SQL', 'V4__partial_unique_active_baseline.sql', -816256150, 'hereo', '2026-05-04 02:11:11.33863', 9, true);
INSERT INTO public.flyway_schema_history VALUES (5, '5', 'index incident occupancy snapshot', 'SQL', 'V5__index_incident_occupancy_snapshot.sql', -1848793975, 'hereo', '2026-05-04 02:11:11.364806', 9, true);


--
-- Data for Name: home; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.home VALUES ('B5F1H1', 5, 1, 1, '101', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F2H1', 5, 2, 1, '201', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F4H1', 5, 4, 1, '401', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F2H1', 8, 2, 1, '201', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F3H1', 8, 3, 1, '301', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F4H1', 8, 4, 1, '401', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F5H1', 8, 5, 1, '501', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F6H1', 8, 6, 1, '601', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F7H1', 8, 7, 1, '701', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F1H1', 10, 1, 1, '101', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F2H1', 10, 2, 1, '201', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F3H1', 10, 3, 1, '301', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F4H1', 10, 4, 1, '401', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F5H1', 10, 5, 1, '501', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F6H1', 10, 6, 1, '601', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F7H1', 10, 7, 1, '701', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F8H1', 10, 8, 1, '801', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F9H1', 10, 9, 1, '901', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F1H1', 8, 1, 1, '101', 45, 'zone_05', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F1H2', 5, 1, 2, '102', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F2H2', 5, 2, 2, '202', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F3H2', 5, 3, 2, '302', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F4H2', 5, 4, 2, '402', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F1H2', 8, 1, 2, '102', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F2H2', 8, 2, 2, '202', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F3H2', 8, 3, 2, '302', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F4H2', 8, 4, 2, '402', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F5H2', 8, 5, 2, '502', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F6H2', 8, 6, 2, '602', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F7H2', 8, 7, 2, '702', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F1H2', 10, 1, 2, '102', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F2H2', 10, 2, 2, '202', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F3H2', 10, 3, 2, '302', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F4H2', 10, 4, 2, '402', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F5H2', 10, 5, 2, '502', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F6H2', 10, 6, 2, '602', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F7H2', 10, 7, 2, '702', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F8H2', 10, 8, 2, '802', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F9H2', 10, 9, 2, '902', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F1H3', 5, 1, 3, '103', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F2H3', 5, 2, 3, '203', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F3H3', 5, 3, 3, '303', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F4H3', 5, 4, 3, '403', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F1H3', 8, 1, 3, '103', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F2H3', 8, 2, 3, '203', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F3H3', 8, 3, 3, '303', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F4H3', 8, 4, 3, '403', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F5H3', 8, 5, 3, '503', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F6H3', 8, 6, 3, '603', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B8F7H3', 8, 7, 3, '703', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F1H3', 10, 1, 3, '103', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F2H3', 10, 2, 3, '203', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F3H3', 10, 3, 3, '303', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F4H3', 10, 4, 3, '403', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F5H3', 10, 5, 3, '503', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F6H3', 10, 6, 3, '603', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F7H3', 10, 7, 3, '703', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F8H3', 10, 8, 3, '803', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B10F9H3', 10, 9, 3, '903', NULL, NULL, '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('B5F3H1', 5, 3, 1, '301', 10, 'region_0:spa:0', '2026-05-09 18:21:24.019543+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0101', 55, 1, 1, '101호', NULL, NULL, '2026-05-11 01:18:22.594499+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0102', 55, 1, 2, '102호', NULL, NULL, '2026-05-11 01:18:22.595586+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0103', 55, 1, 3, '103호', NULL, NULL, '2026-05-11 01:18:22.596352+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0104', 55, 1, 4, '104호', NULL, NULL, '2026-05-11 01:18:22.596989+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0201', 55, 2, 1, '201호', NULL, NULL, '2026-05-11 01:18:22.597623+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0202', 55, 2, 2, '202호', NULL, NULL, '2026-05-11 01:18:22.598244+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0203', 55, 2, 3, '203호', NULL, NULL, '2026-05-11 01:18:22.598797+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0204', 55, 2, 4, '204호', NULL, NULL, '2026-05-11 01:18:22.599312+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0301', 55, 3, 1, '301호', NULL, NULL, '2026-05-11 01:18:22.599795+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0302', 55, 3, 2, '302호', NULL, NULL, '2026-05-11 01:18:22.600365+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0303', 55, 3, 3, '303호', NULL, NULL, '2026-05-11 01:18:22.600933+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0304', 55, 3, 4, '304호', NULL, NULL, '2026-05-11 01:18:22.601459+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0401', 55, 4, 1, '401호', NULL, NULL, '2026-05-11 01:18:22.601934+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0402', 55, 4, 2, '402호', NULL, NULL, '2026-05-11 01:18:22.602343+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0403', 55, 4, 3, '403호', NULL, NULL, '2026-05-11 01:18:22.60283+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0404', 55, 4, 4, '404호', NULL, NULL, '2026-05-11 01:18:22.603251+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0501', 55, 5, 1, '501호', NULL, NULL, '2026-05-11 01:18:22.603664+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0502', 55, 5, 2, '502호', NULL, NULL, '2026-05-11 01:18:22.60409+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0503', 55, 5, 3, '503호', NULL, NULL, '2026-05-11 01:18:22.604462+00', NULL);
INSERT INTO public.home VALUES ('HOME-55-0504', 55, 5, 4, '504호', NULL, NULL, '2026-05-11 01:18:22.604871+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0102', 207, 1, 2, '102호', NULL, NULL, '2026-05-18 08:46:13.815615+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0103', 207, 1, 3, '103호', NULL, NULL, '2026-05-18 08:46:13.816233+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0104', 207, 1, 4, '104호', NULL, NULL, '2026-05-18 08:46:13.816842+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0203', 207, 2, 3, '203호', NULL, NULL, '2026-05-18 08:46:13.818591+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0204', 207, 2, 4, '204호', NULL, NULL, '2026-05-18 08:46:13.819054+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0301', 207, 3, 1, '301호', NULL, NULL, '2026-05-18 08:46:13.819456+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0302', 207, 3, 2, '302호', NULL, NULL, '2026-05-18 08:46:13.819909+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0303', 207, 3, 3, '303호', NULL, NULL, '2026-05-18 08:46:13.820313+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0304', 207, 3, 4, '304호', NULL, NULL, '2026-05-18 08:46:13.820683+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0101', 207, 1, 1, '101호', 29, 'space_1', '2026-05-18 08:46:13.814686+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0201', 207, 2, 1, '201호', 29, 'zone_02', '2026-05-18 08:46:13.817385+00', NULL);
INSERT INTO public.home VALUES ('HOME-207-0202', 207, 2, 2, '202호', 29, 'zone_15', '2026-05-18 08:46:13.818024+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0101', 208, 1, 1, '101호', NULL, NULL, '2026-05-20 11:11:02.126845+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0102', 208, 1, 2, '102호', NULL, NULL, '2026-05-20 11:11:02.130187+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0103', 208, 1, 3, '103호', NULL, NULL, '2026-05-20 11:11:02.130967+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0201', 208, 2, 1, '201호', NULL, NULL, '2026-05-20 11:11:02.132453+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0202', 208, 2, 2, '202호', NULL, NULL, '2026-05-20 11:11:02.13346+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0203', 208, 2, 3, '203호', NULL, NULL, '2026-05-20 11:11:02.134151+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0204', 208, 2, 4, '204호', NULL, NULL, '2026-05-20 11:11:02.13473+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0301', 208, 3, 1, '301호', NULL, NULL, '2026-05-20 11:11:02.135303+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0302', 208, 3, 2, '302호', NULL, NULL, '2026-05-20 11:11:02.135903+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0303', 208, 3, 3, '303호', NULL, NULL, '2026-05-20 11:11:02.136517+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0304', 208, 3, 4, '304호', NULL, NULL, '2026-05-20 11:11:02.137076+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0401', 208, 4, 1, '401호', NULL, NULL, '2026-05-20 11:11:02.137615+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0402', 208, 4, 2, '402호', NULL, NULL, '2026-05-20 11:11:02.138164+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0403', 208, 4, 3, '403호', NULL, NULL, '2026-05-20 11:11:02.138656+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0404', 208, 4, 4, '404호', NULL, NULL, '2026-05-20 11:11:02.139203+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0501', 208, 5, 1, '501호', NULL, NULL, '2026-05-20 11:11:02.139722+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0502', 208, 5, 2, '502호', NULL, NULL, '2026-05-20 11:11:02.140235+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0503', 208, 5, 3, '503호', NULL, NULL, '2026-05-20 11:11:02.140738+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0504', 208, 5, 4, '504호', NULL, NULL, '2026-05-20 11:11:02.141307+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0601', 208, 6, 1, '601호', NULL, NULL, '2026-05-20 11:11:02.141848+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0602', 208, 6, 2, '602호', NULL, NULL, '2026-05-20 11:11:02.142328+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0603', 208, 6, 3, '603호', NULL, NULL, '2026-05-20 11:11:02.142831+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0604', 208, 6, 4, '604호', NULL, NULL, '2026-05-20 11:11:02.143323+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0701', 208, 7, 1, '701호', NULL, NULL, '2026-05-20 11:11:02.143855+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0702', 208, 7, 2, '702호', NULL, NULL, '2026-05-20 11:11:02.14436+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0703', 208, 7, 3, '703호', NULL, NULL, '2026-05-20 11:11:02.144907+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0704', 208, 7, 4, '704호', NULL, NULL, '2026-05-20 11:11:02.145414+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0801', 208, 8, 1, '801호', NULL, NULL, '2026-05-20 11:11:02.145928+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0104', 208, 1, 4, '104호', 43, NULL, '2026-05-20 11:11:02.131681+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0802', 208, 8, 2, '802호', NULL, NULL, '2026-05-20 11:11:02.146448+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0804', 208, 8, 4, '804호', NULL, NULL, '2026-05-20 11:11:02.147582+00', NULL);
INSERT INTO public.home VALUES ('HOME-208-0803', 208, 8, 3, '803호', 43, 'zone_03', '2026-05-20 11:11:02.147068+00', NULL);


--
-- Data for Name: incident; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.incident VALUES (357, 208, 'HOME-208-0803', 'RESCUE', 'CLOSED', '2026-05-20 12:03:00.656825+00', '2026-05-20 12:03:27.83087+00', 'system', false);
INSERT INTO public.incident VALUES (358, 208, 'HOME-208-0803', 'FIRE', 'CLOSED', '2026-05-20 13:13:47.939937+00', '2026-05-20 13:22:54.040293+00', 'system', false);
INSERT INTO public.incident VALUES (359, 208, 'HOME-208-0803', 'FIRE', 'CLOSED', '2026-05-20 13:54:27.938007+00', '2026-05-20 14:15:46.008994+00', 'system', false);
INSERT INTO public.incident VALUES (360, 208, 'HOME-208-0803', 'FIRE', 'CLOSED', '2026-05-20 14:43:53.388021+00', '2026-05-20 14:49:28.607143+00', 'system', false);
INSERT INTO public.incident VALUES (33, 5, 'B5F1H1', 'FIRE', 'CLOSED', '2026-04-10 16:21:24.019543+00', '2026-04-10 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (34, 5, 'B5F1H2', 'FIRE', 'CLOSED', '2026-04-11 16:21:24.019543+00', '2026-04-11 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (35, 5, 'B5F1H3', 'RESCUE', 'CLOSED', '2026-04-12 16:21:24.019543+00', '2026-04-12 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (36, 5, 'B5F2H1', 'FIRE', 'CLOSED', '2026-04-13 16:21:24.019543+00', '2026-04-13 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (45, 8, 'B8F1H1', 'FIRE', 'CLOSED', '2026-04-10 16:21:24.019543+00', '2026-04-10 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (46, 8, 'B8F1H2', 'FIRE', 'CLOSED', '2026-04-11 16:21:24.019543+00', '2026-04-11 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (47, 8, 'B8F1H3', 'RESCUE', 'CLOSED', '2026-04-12 16:21:24.019543+00', '2026-04-12 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (48, 8, 'B8F2H1', 'FIRE', 'CLOSED', '2026-04-13 16:21:24.019543+00', '2026-04-13 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (53, 10, 'B10F1H1', 'FIRE', 'CLOSED', '2026-04-10 16:21:24.019543+00', '2026-04-10 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (54, 10, 'B10F1H2', 'FIRE', 'CLOSED', '2026-04-11 16:21:24.019543+00', '2026-04-11 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (55, 10, 'B10F1H3', 'RESCUE', 'CLOSED', '2026-04-12 16:21:24.019543+00', '2026-04-12 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (56, 10, 'B10F2H1', 'FIRE', 'CLOSED', '2026-04-13 16:21:24.019543+00', '2026-04-13 18:21:24.019543+00', 'test-operator', false);
INSERT INTO public.incident VALUES (362, 208, 'HOME-208-0803', 'RESCUE', 'CLOSED', '2026-05-20 14:49:51.603534+00', '2026-05-20 15:12:33.603867+00', 'system', false);
INSERT INTO public.incident VALUES (343, 207, 'HOME-207-0101', 'RESCUE', 'CLOSED', '2026-05-18 13:48:17.985941+00', '2026-05-18 23:56:45.867+00', 'system', false);
INSERT INTO public.incident VALUES (356, 208, 'HOME-208-0803', 'FIRE', 'CLOSED', '2026-05-20 11:47:04.177519+00', '2026-05-20 11:48:03.975298+00', 'system', false);
INSERT INTO public.incident VALUES (363, 208, 'HOME-208-0803', 'RESCUE', 'ACTIVE', '2026-05-20 15:28:39.456026+00', NULL, NULL, false);
INSERT INTO public.incident VALUES (334, 207, 'HOME-207-0101', 'RESCUE', 'CLOSED', '2026-05-18 09:04:53.897893+00', '2026-05-18 09:05:24.646245+00', 'system', false);
INSERT INTO public.incident VALUES (354, 5, 'B5F1H1', 'RESCUE', 'CLOSED', '2026-05-20 07:49:24.944811+00', '2026-05-20 07:49:27.913657+00', 'system', false);
INSERT INTO public.incident VALUES (335, 207, 'HOME-207-0101', 'RESCUE', 'CLOSED', '2026-05-18 09:05:41.817963+00', '2026-05-18 09:05:59.358525+00', 'system', false);
INSERT INTO public.incident VALUES (338, 207, 'HOME-207-0101', 'RESCUE', 'CLOSED', '2026-05-18 09:42:22.238013+00', '2026-05-18 10:49:08.460013+00', 'system', false);
INSERT INTO public.incident VALUES (337, 5, 'B5F1H3', 'RESCUE', 'CLOSED', '2026-05-18 09:41:54.679041+00', '2026-05-18 10:51:51.932424+00', 'system', false);


--
-- Data for Name: incident_occupancy_snapshot; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.incident_occupancy_snapshot VALUES (16042, 33, 'B5F1H1', '2026-04-10 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16043, 33, 'B5F1H2', '2026-04-10 16:21:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16044, 33, 'B5F1H3', '2026-04-10 16:21:24.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16045, 34, 'B5F1H1', '2026-04-11 16:21:24.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16046, 34, 'B5F1H2', '2026-04-11 16:21:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16047, 34, 'B5F1H3', '2026-04-11 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16048, 35, 'B5F1H1', '2026-04-12 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16049, 35, 'B5F1H2', '2026-04-12 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16050, 35, 'B5F1H3', '2026-04-12 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16051, 36, 'B5F1H1', '2026-04-13 16:21:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16052, 36, 'B5F1H2', '2026-04-13 16:21:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16053, 36, 'B5F1H3', '2026-04-13 16:21:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16078, 45, 'B8F1H1', '2026-04-10 16:21:24.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16079, 45, 'B8F1H2', '2026-04-10 16:21:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16080, 45, 'B8F1H3', '2026-04-10 16:21:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16081, 46, 'B8F1H1', '2026-04-11 16:21:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16082, 46, 'B8F1H2', '2026-04-11 16:21:24.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16083, 46, 'B8F1H3', '2026-04-11 16:21:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16084, 47, 'B8F1H1', '2026-04-12 16:21:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16085, 47, 'B8F1H2', '2026-04-12 16:21:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16086, 47, 'B8F1H3', '2026-04-12 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16087, 48, 'B8F1H1', '2026-04-13 16:21:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16088, 48, 'B8F1H2', '2026-04-13 16:21:24.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16089, 48, 'B8F1H3', '2026-04-13 16:21:24.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16102, 53, 'B10F1H1', '2026-04-10 16:21:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16103, 53, 'B10F1H2', '2026-04-10 16:21:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16104, 53, 'B10F1H3', '2026-04-10 16:21:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16105, 54, 'B10F1H1', '2026-04-11 16:21:24.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16106, 54, 'B10F1H2', '2026-04-11 16:21:24.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16107, 54, 'B10F1H3', '2026-04-11 16:21:24.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16108, 55, 'B10F1H1', '2026-04-12 16:21:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16109, 55, 'B10F1H2', '2026-04-12 16:21:24.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16110, 55, 'B10F1H3', '2026-04-12 16:21:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16111, 56, 'B10F1H1', '2026-04-13 16:21:24.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16112, 56, 'B10F1H2', '2026-04-13 16:21:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16113, 56, 'B10F1H3', '2026-04-13 16:21:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16642, 33, 'B5F1H1', '2026-04-10 16:21:34.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16643, 33, 'B5F1H2', '2026-04-10 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16644, 33, 'B5F1H3', '2026-04-10 16:21:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16645, 34, 'B5F1H1', '2026-04-11 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16646, 34, 'B5F1H2', '2026-04-11 16:21:34.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16647, 34, 'B5F1H3', '2026-04-11 16:21:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16648, 35, 'B5F1H1', '2026-04-12 16:21:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16649, 35, 'B5F1H2', '2026-04-12 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16650, 35, 'B5F1H3', '2026-04-12 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16651, 36, 'B5F1H1', '2026-04-13 16:21:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16652, 36, 'B5F1H2', '2026-04-13 16:21:34.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16653, 36, 'B5F1H3', '2026-04-13 16:21:34.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16678, 45, 'B8F1H1', '2026-04-10 16:21:34.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16679, 45, 'B8F1H2', '2026-04-10 16:21:34.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16680, 45, 'B8F1H3', '2026-04-10 16:21:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16681, 46, 'B8F1H1', '2026-04-11 16:21:34.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16682, 46, 'B8F1H2', '2026-04-11 16:21:34.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16683, 46, 'B8F1H3', '2026-04-11 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16684, 47, 'B8F1H1', '2026-04-12 16:21:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16685, 47, 'B8F1H2', '2026-04-12 16:21:34.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16686, 47, 'B8F1H3', '2026-04-12 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16687, 48, 'B8F1H1', '2026-04-13 16:21:34.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16688, 48, 'B8F1H2', '2026-04-13 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16689, 48, 'B8F1H3', '2026-04-13 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16702, 53, 'B10F1H1', '2026-04-10 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16703, 53, 'B10F1H2', '2026-04-10 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16704, 53, 'B10F1H3', '2026-04-10 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16705, 54, 'B10F1H1', '2026-04-11 16:21:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16706, 54, 'B10F1H2', '2026-04-11 16:21:34.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16707, 54, 'B10F1H3', '2026-04-11 16:21:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16708, 55, 'B10F1H1', '2026-04-12 16:21:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16709, 55, 'B10F1H2', '2026-04-12 16:21:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16710, 55, 'B10F1H3', '2026-04-12 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16711, 56, 'B10F1H1', '2026-04-13 16:21:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16712, 56, 'B10F1H2', '2026-04-13 16:21:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (16713, 56, 'B10F1H3', '2026-04-13 16:21:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17242, 33, 'B5F1H1', '2026-04-10 16:21:44.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17243, 33, 'B5F1H2', '2026-04-10 16:21:44.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17244, 33, 'B5F1H3', '2026-04-10 16:21:44.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17245, 34, 'B5F1H1', '2026-04-11 16:21:44.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17246, 34, 'B5F1H2', '2026-04-11 16:21:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17247, 34, 'B5F1H3', '2026-04-11 16:21:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17248, 35, 'B5F1H1', '2026-04-12 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17249, 35, 'B5F1H2', '2026-04-12 16:21:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17250, 35, 'B5F1H3', '2026-04-12 16:21:44.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17251, 36, 'B5F1H1', '2026-04-13 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17252, 36, 'B5F1H2', '2026-04-13 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17253, 36, 'B5F1H3', '2026-04-13 16:21:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17278, 45, 'B8F1H1', '2026-04-10 16:21:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17279, 45, 'B8F1H2', '2026-04-10 16:21:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17280, 45, 'B8F1H3', '2026-04-10 16:21:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17281, 46, 'B8F1H1', '2026-04-11 16:21:44.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17282, 46, 'B8F1H2', '2026-04-11 16:21:44.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17283, 46, 'B8F1H3', '2026-04-11 16:21:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17284, 47, 'B8F1H1', '2026-04-12 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17285, 47, 'B8F1H2', '2026-04-12 16:21:44.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17286, 47, 'B8F1H3', '2026-04-12 16:21:44.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17287, 48, 'B8F1H1', '2026-04-13 16:21:44.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17288, 48, 'B8F1H2', '2026-04-13 16:21:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17289, 48, 'B8F1H3', '2026-04-13 16:21:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17302, 53, 'B10F1H1', '2026-04-10 16:21:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17303, 53, 'B10F1H2', '2026-04-10 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17304, 53, 'B10F1H3', '2026-04-10 16:21:44.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17305, 54, 'B10F1H1', '2026-04-11 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17306, 54, 'B10F1H2', '2026-04-11 16:21:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17307, 54, 'B10F1H3', '2026-04-11 16:21:44.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17308, 55, 'B10F1H1', '2026-04-12 16:21:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17309, 55, 'B10F1H2', '2026-04-12 16:21:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17310, 55, 'B10F1H3', '2026-04-12 16:21:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17311, 56, 'B10F1H1', '2026-04-13 16:21:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17312, 56, 'B10F1H2', '2026-04-13 16:21:44.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17313, 56, 'B10F1H3', '2026-04-13 16:21:44.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17842, 33, 'B5F1H1', '2026-04-10 16:21:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17843, 33, 'B5F1H2', '2026-04-10 16:21:54.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17844, 33, 'B5F1H3', '2026-04-10 16:21:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17845, 34, 'B5F1H1', '2026-04-11 16:21:54.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17846, 34, 'B5F1H2', '2026-04-11 16:21:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17847, 34, 'B5F1H3', '2026-04-11 16:21:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17848, 35, 'B5F1H1', '2026-04-12 16:21:54.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17849, 35, 'B5F1H2', '2026-04-12 16:21:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17850, 35, 'B5F1H3', '2026-04-12 16:21:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17851, 36, 'B5F1H1', '2026-04-13 16:21:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17852, 36, 'B5F1H2', '2026-04-13 16:21:54.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17853, 36, 'B5F1H3', '2026-04-13 16:21:54.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17878, 45, 'B8F1H1', '2026-04-10 16:21:54.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17879, 45, 'B8F1H2', '2026-04-10 16:21:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17880, 45, 'B8F1H3', '2026-04-10 16:21:54.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17881, 46, 'B8F1H1', '2026-04-11 16:21:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17882, 46, 'B8F1H2', '2026-04-11 16:21:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17883, 46, 'B8F1H3', '2026-04-11 16:21:54.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17884, 47, 'B8F1H1', '2026-04-12 16:21:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17885, 47, 'B8F1H2', '2026-04-12 16:21:54.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17886, 47, 'B8F1H3', '2026-04-12 16:21:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17887, 48, 'B8F1H1', '2026-04-13 16:21:54.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17888, 48, 'B8F1H2', '2026-04-13 16:21:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17889, 48, 'B8F1H3', '2026-04-13 16:21:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17902, 53, 'B10F1H1', '2026-04-10 16:21:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17903, 53, 'B10F1H2', '2026-04-10 16:21:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17904, 53, 'B10F1H3', '2026-04-10 16:21:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17905, 54, 'B10F1H1', '2026-04-11 16:21:54.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17906, 54, 'B10F1H2', '2026-04-11 16:21:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17907, 54, 'B10F1H3', '2026-04-11 16:21:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17908, 55, 'B10F1H1', '2026-04-12 16:21:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17909, 55, 'B10F1H2', '2026-04-12 16:21:54.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17910, 55, 'B10F1H3', '2026-04-12 16:21:54.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17911, 56, 'B10F1H1', '2026-04-13 16:21:54.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17912, 56, 'B10F1H2', '2026-04-13 16:21:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (17913, 56, 'B10F1H3', '2026-04-13 16:21:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18442, 33, 'B5F1H1', '2026-04-10 16:22:04.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18443, 33, 'B5F1H2', '2026-04-10 16:22:04.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18444, 33, 'B5F1H3', '2026-04-10 16:22:04.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18445, 34, 'B5F1H1', '2026-04-11 16:22:04.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18446, 34, 'B5F1H2', '2026-04-11 16:22:04.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18447, 34, 'B5F1H3', '2026-04-11 16:22:04.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18448, 35, 'B5F1H1', '2026-04-12 16:22:04.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18449, 35, 'B5F1H2', '2026-04-12 16:22:04.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18450, 35, 'B5F1H3', '2026-04-12 16:22:04.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18451, 36, 'B5F1H1', '2026-04-13 16:22:04.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18452, 36, 'B5F1H2', '2026-04-13 16:22:04.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18453, 36, 'B5F1H3', '2026-04-13 16:22:04.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18478, 45, 'B8F1H1', '2026-04-10 16:22:04.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18479, 45, 'B8F1H2', '2026-04-10 16:22:04.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18480, 45, 'B8F1H3', '2026-04-10 16:22:04.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18481, 46, 'B8F1H1', '2026-04-11 16:22:04.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18482, 46, 'B8F1H2', '2026-04-11 16:22:04.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18483, 46, 'B8F1H3', '2026-04-11 16:22:04.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18484, 47, 'B8F1H1', '2026-04-12 16:22:04.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18485, 47, 'B8F1H2', '2026-04-12 16:22:04.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18486, 47, 'B8F1H3', '2026-04-12 16:22:04.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18487, 48, 'B8F1H1', '2026-04-13 16:22:04.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18488, 48, 'B8F1H2', '2026-04-13 16:22:04.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18489, 48, 'B8F1H3', '2026-04-13 16:22:04.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18502, 53, 'B10F1H1', '2026-04-10 16:22:04.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18503, 53, 'B10F1H2', '2026-04-10 16:22:04.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18504, 53, 'B10F1H3', '2026-04-10 16:22:04.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18505, 54, 'B10F1H1', '2026-04-11 16:22:04.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18506, 54, 'B10F1H2', '2026-04-11 16:22:04.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18507, 54, 'B10F1H3', '2026-04-11 16:22:04.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18508, 55, 'B10F1H1', '2026-04-12 16:22:04.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18509, 55, 'B10F1H2', '2026-04-12 16:22:04.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18510, 55, 'B10F1H3', '2026-04-12 16:22:04.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18511, 56, 'B10F1H1', '2026-04-13 16:22:04.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18512, 56, 'B10F1H2', '2026-04-13 16:22:04.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (18513, 56, 'B10F1H3', '2026-04-13 16:22:04.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19042, 33, 'B5F1H1', '2026-04-10 16:22:14.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19043, 33, 'B5F1H2', '2026-04-10 16:22:14.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19044, 33, 'B5F1H3', '2026-04-10 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19045, 34, 'B5F1H1', '2026-04-11 16:22:14.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19046, 34, 'B5F1H2', '2026-04-11 16:22:14.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19047, 34, 'B5F1H3', '2026-04-11 16:22:14.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19048, 35, 'B5F1H1', '2026-04-12 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19049, 35, 'B5F1H2', '2026-04-12 16:22:14.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19050, 35, 'B5F1H3', '2026-04-12 16:22:14.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19051, 36, 'B5F1H1', '2026-04-13 16:22:14.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19052, 36, 'B5F1H2', '2026-04-13 16:22:14.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19053, 36, 'B5F1H3', '2026-04-13 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19078, 45, 'B8F1H1', '2026-04-10 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19079, 45, 'B8F1H2', '2026-04-10 16:22:14.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19080, 45, 'B8F1H3', '2026-04-10 16:22:14.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19081, 46, 'B8F1H1', '2026-04-11 16:22:14.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19082, 46, 'B8F1H2', '2026-04-11 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19083, 46, 'B8F1H3', '2026-04-11 16:22:14.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19084, 47, 'B8F1H1', '2026-04-12 16:22:14.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19085, 47, 'B8F1H2', '2026-04-12 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19086, 47, 'B8F1H3', '2026-04-12 16:22:14.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19087, 48, 'B8F1H1', '2026-04-13 16:22:14.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19088, 48, 'B8F1H2', '2026-04-13 16:22:14.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19089, 48, 'B8F1H3', '2026-04-13 16:22:14.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19102, 53, 'B10F1H1', '2026-04-10 16:22:14.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19103, 53, 'B10F1H2', '2026-04-10 16:22:14.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19104, 53, 'B10F1H3', '2026-04-10 16:22:14.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19105, 54, 'B10F1H1', '2026-04-11 16:22:14.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19106, 54, 'B10F1H2', '2026-04-11 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19107, 54, 'B10F1H3', '2026-04-11 16:22:14.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19108, 55, 'B10F1H1', '2026-04-12 16:22:14.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19109, 55, 'B10F1H2', '2026-04-12 16:22:14.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19110, 55, 'B10F1H3', '2026-04-12 16:22:14.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19111, 56, 'B10F1H1', '2026-04-13 16:22:14.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19112, 56, 'B10F1H2', '2026-04-13 16:22:14.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19113, 56, 'B10F1H3', '2026-04-13 16:22:14.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19642, 33, 'B5F1H1', '2026-04-10 16:22:24.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19643, 33, 'B5F1H2', '2026-04-10 16:22:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19644, 33, 'B5F1H3', '2026-04-10 16:22:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19645, 34, 'B5F1H1', '2026-04-11 16:22:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19646, 34, 'B5F1H2', '2026-04-11 16:22:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19647, 34, 'B5F1H3', '2026-04-11 16:22:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19648, 35, 'B5F1H1', '2026-04-12 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19649, 35, 'B5F1H2', '2026-04-12 16:22:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19650, 35, 'B5F1H3', '2026-04-12 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19651, 36, 'B5F1H1', '2026-04-13 16:22:24.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19652, 36, 'B5F1H2', '2026-04-13 16:22:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19653, 36, 'B5F1H3', '2026-04-13 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19678, 45, 'B8F1H1', '2026-04-10 16:22:24.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19679, 45, 'B8F1H2', '2026-04-10 16:22:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19680, 45, 'B8F1H3', '2026-04-10 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19681, 46, 'B8F1H1', '2026-04-11 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19682, 46, 'B8F1H2', '2026-04-11 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19683, 46, 'B8F1H3', '2026-04-11 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19684, 47, 'B8F1H1', '2026-04-12 16:22:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19685, 47, 'B8F1H2', '2026-04-12 16:22:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19686, 47, 'B8F1H3', '2026-04-12 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19687, 48, 'B8F1H1', '2026-04-13 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19688, 48, 'B8F1H2', '2026-04-13 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19689, 48, 'B8F1H3', '2026-04-13 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19702, 53, 'B10F1H1', '2026-04-10 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19703, 53, 'B10F1H2', '2026-04-10 16:22:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19704, 53, 'B10F1H3', '2026-04-10 16:22:24.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19705, 54, 'B10F1H1', '2026-04-11 16:22:24.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19706, 54, 'B10F1H2', '2026-04-11 16:22:24.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19707, 54, 'B10F1H3', '2026-04-11 16:22:24.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19708, 55, 'B10F1H1', '2026-04-12 16:22:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19709, 55, 'B10F1H2', '2026-04-12 16:22:24.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19710, 55, 'B10F1H3', '2026-04-12 16:22:24.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19711, 56, 'B10F1H1', '2026-04-13 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19712, 56, 'B10F1H2', '2026-04-13 16:22:24.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (19713, 56, 'B10F1H3', '2026-04-13 16:22:24.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20242, 33, 'B5F1H1', '2026-04-10 16:22:34.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20243, 33, 'B5F1H2', '2026-04-10 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20244, 33, 'B5F1H3', '2026-04-10 16:22:34.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20245, 34, 'B5F1H1', '2026-04-11 16:22:34.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20246, 34, 'B5F1H2', '2026-04-11 16:22:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20247, 34, 'B5F1H3', '2026-04-11 16:22:34.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20248, 35, 'B5F1H1', '2026-04-12 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20249, 35, 'B5F1H2', '2026-04-12 16:22:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20250, 35, 'B5F1H3', '2026-04-12 16:22:34.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20251, 36, 'B5F1H1', '2026-04-13 16:22:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20252, 36, 'B5F1H2', '2026-04-13 16:22:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20253, 36, 'B5F1H3', '2026-04-13 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20278, 45, 'B8F1H1', '2026-04-10 16:22:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20279, 45, 'B8F1H2', '2026-04-10 16:22:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20280, 45, 'B8F1H3', '2026-04-10 16:22:34.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20281, 46, 'B8F1H1', '2026-04-11 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20282, 46, 'B8F1H2', '2026-04-11 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20283, 46, 'B8F1H3', '2026-04-11 16:22:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20284, 47, 'B8F1H1', '2026-04-12 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20285, 47, 'B8F1H2', '2026-04-12 16:22:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20286, 47, 'B8F1H3', '2026-04-12 16:22:34.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20287, 48, 'B8F1H1', '2026-04-13 16:22:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20288, 48, 'B8F1H2', '2026-04-13 16:22:34.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20289, 48, 'B8F1H3', '2026-04-13 16:22:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20302, 53, 'B10F1H1', '2026-04-10 16:22:34.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20303, 53, 'B10F1H2', '2026-04-10 16:22:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20304, 53, 'B10F1H3', '2026-04-10 16:22:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20305, 54, 'B10F1H1', '2026-04-11 16:22:34.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20306, 54, 'B10F1H2', '2026-04-11 16:22:34.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20307, 54, 'B10F1H3', '2026-04-11 16:22:34.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20308, 55, 'B10F1H1', '2026-04-12 16:22:34.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20309, 55, 'B10F1H2', '2026-04-12 16:22:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20310, 55, 'B10F1H3', '2026-04-12 16:22:34.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20311, 56, 'B10F1H1', '2026-04-13 16:22:34.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20312, 56, 'B10F1H2', '2026-04-13 16:22:34.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20313, 56, 'B10F1H3', '2026-04-13 16:22:34.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20842, 33, 'B5F1H1', '2026-04-10 16:22:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20843, 33, 'B5F1H2', '2026-04-10 16:22:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20844, 33, 'B5F1H3', '2026-04-10 16:22:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20845, 34, 'B5F1H1', '2026-04-11 16:22:44.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20846, 34, 'B5F1H2', '2026-04-11 16:22:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20847, 34, 'B5F1H3', '2026-04-11 16:22:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20848, 35, 'B5F1H1', '2026-04-12 16:22:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20849, 35, 'B5F1H2', '2026-04-12 16:22:44.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20850, 35, 'B5F1H3', '2026-04-12 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20851, 36, 'B5F1H1', '2026-04-13 16:22:44.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20852, 36, 'B5F1H2', '2026-04-13 16:22:44.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20853, 36, 'B5F1H3', '2026-04-13 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20878, 45, 'B8F1H1', '2026-04-10 16:22:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20879, 45, 'B8F1H2', '2026-04-10 16:22:44.019543+00', 2, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20880, 45, 'B8F1H3', '2026-04-10 16:22:44.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20881, 46, 'B8F1H1', '2026-04-11 16:22:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20882, 46, 'B8F1H2', '2026-04-11 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20883, 46, 'B8F1H3', '2026-04-11 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20884, 47, 'B8F1H1', '2026-04-12 16:22:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20885, 47, 'B8F1H2', '2026-04-12 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20886, 47, 'B8F1H3', '2026-04-12 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20887, 48, 'B8F1H1', '2026-04-13 16:22:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20888, 48, 'B8F1H2', '2026-04-13 16:22:44.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20889, 48, 'B8F1H3', '2026-04-13 16:22:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20902, 53, 'B10F1H1', '2026-04-10 16:22:44.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20903, 53, 'B10F1H2', '2026-04-10 16:22:44.019543+00', 1, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20904, 53, 'B10F1H3', '2026-04-10 16:22:44.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20905, 54, 'B10F1H1', '2026-04-11 16:22:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20906, 54, 'B10F1H2', '2026-04-11 16:22:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20907, 54, 'B10F1H3', '2026-04-11 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20908, 55, 'B10F1H1', '2026-04-12 16:22:44.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20909, 55, 'B10F1H2', '2026-04-12 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20910, 55, 'B10F1H3', '2026-04-12 16:22:44.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20911, 56, 'B10F1H1', '2026-04-13 16:22:44.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20912, 56, 'B10F1H2', '2026-04-13 16:22:44.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (20913, 56, 'B10F1H3', '2026-04-13 16:22:44.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21442, 33, 'B5F1H1', '2026-04-10 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21443, 33, 'B5F1H2', '2026-04-10 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21444, 33, 'B5F1H3', '2026-04-10 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21445, 34, 'B5F1H1', '2026-04-11 16:22:54.019543+00', 0, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21446, 34, 'B5F1H2', '2026-04-11 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21447, 34, 'B5F1H3', '2026-04-11 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21448, 35, 'B5F1H1', '2026-04-12 16:22:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21449, 35, 'B5F1H2', '2026-04-12 16:22:54.019543+00', 0, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21450, 35, 'B5F1H3', '2026-04-12 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21451, 36, 'B5F1H1', '2026-04-13 16:22:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21452, 36, 'B5F1H2', '2026-04-13 16:22:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21453, 36, 'B5F1H3', '2026-04-13 16:22:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21478, 45, 'B8F1H1', '2026-04-10 16:22:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21479, 45, 'B8F1H2', '2026-04-10 16:22:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21480, 45, 'B8F1H3', '2026-04-10 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21481, 46, 'B8F1H1', '2026-04-11 16:22:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21482, 46, 'B8F1H2', '2026-04-11 16:22:54.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21483, 46, 'B8F1H3', '2026-04-11 16:22:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21484, 47, 'B8F1H1', '2026-04-12 16:22:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21485, 47, 'B8F1H2', '2026-04-12 16:22:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21486, 47, 'B8F1H3', '2026-04-12 16:22:54.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21487, 48, 'B8F1H1', '2026-04-13 16:22:54.019543+00', 0, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21488, 48, 'B8F1H2', '2026-04-13 16:22:54.019543+00', 1, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21489, 48, 'B8F1H3', '2026-04-13 16:22:54.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21502, 53, 'B10F1H1', '2026-04-10 16:22:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21503, 53, 'B10F1H2', '2026-04-10 16:22:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21504, 53, 'B10F1H3', '2026-04-10 16:22:54.019543+00', 3, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21505, 54, 'B10F1H1', '2026-04-11 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21506, 54, 'B10F1H2', '2026-04-11 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21507, 54, 'B10F1H3', '2026-04-11 16:22:54.019543+00', 3, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21508, 55, 'B10F1H1', '2026-04-12 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21509, 55, 'B10F1H2', '2026-04-12 16:22:54.019543+00', 2, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21510, 55, 'B10F1H3', '2026-04-12 16:22:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21511, 56, 'B10F1H1', '2026-04-13 16:22:54.019543+00', 2, 'STABLE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21512, 56, 'B10F1H2', '2026-04-13 16:22:54.019543+00', 1, 'WEAK', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (21513, 56, 'B10F1H3', '2026-04-13 16:22:54.019543+00', 3, 'NONE', '[]', '{1,2,3}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581491, 358, 'HOME-208-0803', '2026-05-20 13:13:57.223587+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581492, 358, 'HOME-208-0803', '2026-05-20 13:14:07.224245+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581493, 358, 'HOME-208-0803', '2026-05-20 13:14:17.22366+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581494, 358, 'HOME-208-0803', '2026-05-20 13:14:27.223347+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581495, 358, 'HOME-208-0803', '2026-05-20 13:14:37.223512+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581496, 358, 'HOME-208-0803', '2026-05-20 13:14:47.223079+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581497, 358, 'HOME-208-0803', '2026-05-20 13:14:57.223872+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581498, 358, 'HOME-208-0803', '2026-05-20 13:15:07.223168+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581499, 358, 'HOME-208-0803', '2026-05-20 13:15:17.223036+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581500, 358, 'HOME-208-0803', '2026-05-20 13:15:27.223331+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581501, 358, 'HOME-208-0803', '2026-05-20 13:15:37.223146+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581502, 358, 'HOME-208-0803', '2026-05-20 13:15:47.223425+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581503, 358, 'HOME-208-0803', '2026-05-20 13:15:57.224171+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581504, 358, 'HOME-208-0803', '2026-05-20 13:16:07.223136+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581505, 358, 'HOME-208-0803', '2026-05-20 13:16:17.223342+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581506, 358, 'HOME-208-0803', '2026-05-20 13:16:27.226342+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581507, 358, 'HOME-208-0803', '2026-05-20 13:16:37.223302+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581508, 358, 'HOME-208-0803', '2026-05-20 13:16:47.223211+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581509, 358, 'HOME-208-0803', '2026-05-20 13:16:57.223376+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581510, 358, 'HOME-208-0803', '2026-05-20 13:17:07.226553+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581511, 358, 'HOME-208-0803', '2026-05-20 13:17:17.223984+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581512, 358, 'HOME-208-0803', '2026-05-20 13:17:27.223349+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581513, 358, 'HOME-208-0803', '2026-05-20 13:17:37.222938+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581514, 358, 'HOME-208-0803', '2026-05-20 13:17:47.222926+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581515, 358, 'HOME-208-0803', '2026-05-20 13:17:57.223096+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581516, 358, 'HOME-208-0803', '2026-05-20 13:18:07.223252+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581517, 358, 'HOME-208-0803', '2026-05-20 13:18:17.223145+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581518, 358, 'HOME-208-0803', '2026-05-20 13:18:27.222596+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581519, 358, 'HOME-208-0803', '2026-05-20 13:18:37.223895+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581520, 358, 'HOME-208-0803', '2026-05-20 13:18:47.222665+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581521, 358, 'HOME-208-0803', '2026-05-20 13:18:57.222581+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581522, 358, 'HOME-208-0803', '2026-05-20 13:19:07.223164+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581523, 358, 'HOME-208-0803', '2026-05-20 13:19:17.223148+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581524, 358, 'HOME-208-0803', '2026-05-20 13:19:27.222941+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581525, 358, 'HOME-208-0803', '2026-05-20 13:19:37.223056+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581526, 358, 'HOME-208-0803', '2026-05-20 13:19:47.226476+00', 0, 'NONE', '[]', '{1,2,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581527, 358, 'HOME-208-0803', '2026-05-20 13:19:57.22408+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581528, 358, 'HOME-208-0803', '2026-05-20 13:20:07.223369+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581529, 358, 'HOME-208-0803', '2026-05-20 13:20:17.223314+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581530, 358, 'HOME-208-0803', '2026-05-20 13:20:27.223213+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581531, 358, 'HOME-208-0803', '2026-05-20 13:20:37.223001+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581532, 358, 'HOME-208-0803', '2026-05-20 13:20:47.223361+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581533, 358, 'HOME-208-0803', '2026-05-20 13:20:57.223267+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581534, 358, 'HOME-208-0803', '2026-05-20 13:21:07.223681+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581535, 358, 'HOME-208-0803', '2026-05-20 13:21:17.223244+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581536, 358, 'HOME-208-0803', '2026-05-20 13:21:27.22296+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581537, 358, 'HOME-208-0803', '2026-05-20 13:21:37.223464+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581538, 358, 'HOME-208-0803', '2026-05-20 13:21:47.223257+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581539, 358, 'HOME-208-0803', '2026-05-20 13:21:57.223103+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581540, 358, 'HOME-208-0803', '2026-05-20 13:22:07.223019+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581541, 358, 'HOME-208-0803', '2026-05-20 13:22:17.223088+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581542, 358, 'HOME-208-0803', '2026-05-20 13:22:27.223111+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581543, 358, 'HOME-208-0803', '2026-05-20 13:22:37.222991+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581544, 358, 'HOME-208-0803', '2026-05-20 13:22:47.222888+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581545, 359, 'HOME-208-0803', '2026-05-20 13:54:37.222717+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581546, 359, 'HOME-208-0803', '2026-05-20 13:54:47.222815+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581547, 359, 'HOME-208-0803', '2026-05-20 13:54:57.222567+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581548, 359, 'HOME-208-0803', '2026-05-20 13:55:07.22285+00', 0, 'NONE', '[]', '{1,3,4,5,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581549, 359, 'HOME-208-0803', '2026-05-20 13:55:17.222546+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581550, 359, 'HOME-208-0803', '2026-05-20 13:55:27.222603+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581552, 359, 'HOME-208-0803', '2026-05-20 13:55:47.222817+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581553, 359, 'HOME-208-0803', '2026-05-20 13:55:57.226211+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581554, 359, 'HOME-208-0803', '2026-05-20 13:56:07.222672+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581555, 359, 'HOME-208-0803', '2026-05-20 13:56:17.22321+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581556, 359, 'HOME-208-0803', '2026-05-20 13:56:27.222835+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581557, 359, 'HOME-208-0803', '2026-05-20 13:56:37.222526+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581558, 359, 'HOME-208-0803', '2026-05-20 13:56:47.223213+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581559, 359, 'HOME-208-0803', '2026-05-20 13:56:57.222618+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581560, 359, 'HOME-208-0803', '2026-05-20 13:57:07.222507+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581561, 359, 'HOME-208-0803', '2026-05-20 13:57:17.222844+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581562, 359, 'HOME-208-0803', '2026-05-20 13:57:27.222586+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581563, 359, 'HOME-208-0803', '2026-05-20 13:57:37.222598+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581565, 359, 'HOME-208-0803', '2026-05-20 13:57:57.226201+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581569, 359, 'HOME-208-0803', '2026-05-20 13:58:37.222584+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581573, 359, 'HOME-208-0803', '2026-05-20 13:59:17.222619+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581576, 359, 'HOME-208-0803', '2026-05-20 13:59:47.222815+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581586, 359, 'HOME-208-0803', '2026-05-20 14:01:27.224219+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581597, 359, 'HOME-208-0803', '2026-05-20 14:03:17.222852+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581598, 359, 'HOME-208-0803', '2026-05-20 14:03:27.225989+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581599, 359, 'HOME-208-0803', '2026-05-20 14:03:37.222956+00', 0, 'NONE', '[]', '{2,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581602, 359, 'HOME-208-0803', '2026-05-20 14:04:07.223361+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581604, 359, 'HOME-208-0803', '2026-05-20 14:04:27.223205+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581607, 359, 'HOME-208-0803', '2026-05-20 14:04:57.22323+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581608, 359, 'HOME-208-0803', '2026-05-20 14:05:07.222983+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581613, 359, 'HOME-208-0803', '2026-05-20 14:05:57.223006+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581614, 359, 'HOME-208-0803', '2026-05-20 14:06:07.223136+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581615, 359, 'HOME-208-0803', '2026-05-20 14:06:17.223379+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581616, 359, 'HOME-208-0803', '2026-05-20 14:06:27.222929+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581619, 359, 'HOME-208-0803', '2026-05-20 14:06:57.223114+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581621, 359, 'HOME-208-0803', '2026-05-20 14:07:17.223218+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581622, 359, 'HOME-208-0803', '2026-05-20 14:07:27.223014+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581623, 359, 'HOME-208-0803', '2026-05-20 14:07:37.222978+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581624, 359, 'HOME-208-0803', '2026-05-20 14:07:47.222881+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581625, 359, 'HOME-208-0803', '2026-05-20 14:07:57.225969+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581627, 359, 'HOME-208-0803', '2026-05-20 14:08:17.224231+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581628, 359, 'HOME-208-0803', '2026-05-20 14:08:27.223143+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581629, 359, 'HOME-208-0803', '2026-05-20 14:08:37.223118+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581630, 359, 'HOME-208-0803', '2026-05-20 14:08:47.224045+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581631, 359, 'HOME-208-0803', '2026-05-20 14:08:57.223161+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581632, 359, 'HOME-208-0803', '2026-05-20 14:09:07.223075+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581633, 359, 'HOME-208-0803', '2026-05-20 14:09:17.22314+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581634, 359, 'HOME-208-0803', '2026-05-20 14:09:27.223145+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581636, 359, 'HOME-208-0803', '2026-05-20 14:09:47.223288+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581639, 359, 'HOME-208-0803', '2026-05-20 14:10:17.223141+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581640, 359, 'HOME-208-0803', '2026-05-20 14:10:27.223114+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581641, 359, 'HOME-208-0803', '2026-05-20 14:10:37.222865+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581645, 359, 'HOME-208-0803', '2026-05-20 14:11:17.222898+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581649, 359, 'HOME-208-0803', '2026-05-20 14:11:57.22657+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581656, 359, 'HOME-208-0803', '2026-05-20 14:13:07.223229+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581659, 359, 'HOME-208-0803', '2026-05-20 14:13:37.223226+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581660, 359, 'HOME-208-0803', '2026-05-20 14:13:47.223369+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581666, 359, 'HOME-208-0803', '2026-05-20 14:14:47.223019+00', 0, 'NONE', '[]', '{2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581667, 359, 'HOME-208-0803', '2026-05-20 14:14:57.223022+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581668, 359, 'HOME-208-0803', '2026-05-20 14:15:07.22286+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581669, 359, 'HOME-208-0803', '2026-05-20 14:15:17.224902+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581670, 359, 'HOME-208-0803', '2026-05-20 14:15:27.222932+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581671, 359, 'HOME-208-0803', '2026-05-20 14:15:37.22334+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581726, 362, 'HOME-208-0803', '2026-05-20 14:53:17.226318+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581728, 362, 'HOME-208-0803', '2026-05-20 14:53:37.223527+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581735, 362, 'HOME-208-0803', '2026-05-20 14:54:47.223306+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581737, 362, 'HOME-208-0803', '2026-05-20 14:55:07.223105+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581741, 362, 'HOME-208-0803', '2026-05-20 14:55:47.223091+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581744, 362, 'HOME-208-0803', '2026-05-20 14:56:17.222809+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581747, 362, 'HOME-208-0803', '2026-05-20 14:56:47.223314+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581748, 362, 'HOME-208-0803', '2026-05-20 14:56:57.222893+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581750, 362, 'HOME-208-0803', '2026-05-20 14:57:17.223046+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581751, 362, 'HOME-208-0803', '2026-05-20 14:57:27.223127+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581753, 362, 'HOME-208-0803', '2026-05-20 14:57:47.222828+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581754, 362, 'HOME-208-0803', '2026-05-20 14:57:57.222807+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581757, 362, 'HOME-208-0803', '2026-05-20 14:58:27.222674+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581758, 362, 'HOME-208-0803', '2026-05-20 14:58:37.222668+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581759, 362, 'HOME-208-0803', '2026-05-20 14:58:47.224245+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581761, 362, 'HOME-208-0803', '2026-05-20 14:59:07.222542+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581763, 362, 'HOME-208-0803', '2026-05-20 14:59:27.2258+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581765, 362, 'HOME-208-0803', '2026-05-20 14:59:47.223298+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581767, 362, 'HOME-208-0803', '2026-05-20 15:00:07.223079+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581768, 362, 'HOME-208-0803', '2026-05-20 15:00:17.223187+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581772, 362, 'HOME-208-0803', '2026-05-20 15:00:57.22322+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581773, 362, 'HOME-208-0803', '2026-05-20 15:01:07.223082+00', 0, 'NONE', '[]', '{1,2,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581775, 362, 'HOME-208-0803', '2026-05-20 15:01:27.223029+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581778, 362, 'HOME-208-0803', '2026-05-20 15:01:57.223169+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581779, 362, 'HOME-208-0803', '2026-05-20 15:02:07.223183+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581782, 362, 'HOME-208-0803', '2026-05-20 15:02:37.222901+00', 0, 'NONE', '[]', '{1,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581783, 362, 'HOME-208-0803', '2026-05-20 15:02:47.223327+00', 0, 'NONE', '[]', '{1,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581798, 362, 'HOME-208-0803', '2026-05-20 15:05:17.225861+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581801, 362, 'HOME-208-0803', '2026-05-20 15:05:47.22385+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581803, 362, 'HOME-208-0803', '2026-05-20 15:06:07.223284+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581807, 362, 'HOME-208-0803', '2026-05-20 15:06:47.223219+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581808, 362, 'HOME-208-0803', '2026-05-20 15:06:57.223369+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581809, 362, 'HOME-208-0803', '2026-05-20 15:07:07.223201+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581810, 362, 'HOME-208-0803', '2026-05-20 15:07:17.222856+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581811, 362, 'HOME-208-0803', '2026-05-20 15:07:27.222939+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581813, 362, 'HOME-208-0803', '2026-05-20 15:07:47.224281+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581814, 362, 'HOME-208-0803', '2026-05-20 15:07:57.223256+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581815, 362, 'HOME-208-0803', '2026-05-20 15:08:07.222863+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581818, 362, 'HOME-208-0803', '2026-05-20 15:08:37.223165+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581820, 362, 'HOME-208-0803', '2026-05-20 15:08:57.222555+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581821, 362, 'HOME-208-0803', '2026-05-20 15:09:07.223199+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581823, 362, 'HOME-208-0803', '2026-05-20 15:09:27.222658+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581841, 362, 'HOME-208-0803', '2026-05-20 15:12:27.224121+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581842, 363, 'HOME-208-0803', '2026-05-20 15:28:41.134795+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581843, 363, 'HOME-208-0803', '2026-05-20 15:28:51.130632+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581844, 363, 'HOME-208-0803', '2026-05-20 15:29:01.128868+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581845, 363, 'HOME-208-0803', '2026-05-20 15:29:11.128466+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581846, 363, 'HOME-208-0803', '2026-05-20 15:29:21.128627+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581848, 363, 'HOME-208-0803', '2026-05-20 15:29:41.128093+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581849, 363, 'HOME-208-0803', '2026-05-20 15:29:51.128615+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581850, 363, 'HOME-208-0803', '2026-05-20 15:30:01.12823+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581851, 363, 'HOME-208-0803', '2026-05-20 15:30:11.127419+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581852, 363, 'HOME-208-0803', '2026-05-20 15:30:21.127632+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581853, 363, 'HOME-208-0803', '2026-05-20 15:30:31.128369+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581854, 363, 'HOME-208-0803', '2026-05-20 15:30:41.128528+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581855, 363, 'HOME-208-0803', '2026-05-20 15:30:51.128235+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581856, 363, 'HOME-208-0803', '2026-05-20 15:31:01.127676+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581857, 363, 'HOME-208-0803', '2026-05-20 15:31:11.127747+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581858, 363, 'HOME-208-0803', '2026-05-20 15:31:21.127248+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581859, 363, 'HOME-208-0803', '2026-05-20 15:31:31.127486+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581860, 363, 'HOME-208-0803', '2026-05-20 15:31:41.128249+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581862, 363, 'HOME-208-0803', '2026-05-20 15:32:01.127472+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581865, 363, 'HOME-208-0803', '2026-05-20 15:32:31.127742+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581551, 359, 'HOME-208-0803', '2026-05-20 13:55:37.222729+00', 1, 'WEAK', '[{"x": 0.7315, "y": 0.6413, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581564, 359, 'HOME-208-0803', '2026-05-20 13:57:47.223092+00', 1, 'STABLE', '[{"x": 0.568, "y": 0.4931, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581566, 359, 'HOME-208-0803', '2026-05-20 13:58:07.223124+00', 0, 'NONE', '[]', '{1,2,3,4,5,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581567, 359, 'HOME-208-0803', '2026-05-20 13:58:17.22304+00', 0, 'NONE', '[]', '{1,2,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581568, 359, 'HOME-208-0803', '2026-05-20 13:58:27.223598+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581570, 359, 'HOME-208-0803', '2026-05-20 13:58:47.222828+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581571, 359, 'HOME-208-0803', '2026-05-20 13:58:57.223218+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581572, 359, 'HOME-208-0803', '2026-05-20 13:59:07.222966+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581574, 359, 'HOME-208-0803', '2026-05-20 13:59:27.222552+00', 1, 'STABLE', '[{"x": 0.7269, "y": 0.6835, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581578, 359, 'HOME-208-0803', '2026-05-20 14:00:07.222539+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581579, 359, 'HOME-208-0803', '2026-05-20 14:00:17.222825+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581580, 359, 'HOME-208-0803', '2026-05-20 14:00:27.222704+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581581, 359, 'HOME-208-0803', '2026-05-20 14:00:37.222612+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581582, 359, 'HOME-208-0803', '2026-05-20 14:00:47.222657+00', 1, 'WEAK', '[{"x": 0.6978, "y": 0.6033, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581583, 359, 'HOME-208-0803', '2026-05-20 14:00:57.222534+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581585, 359, 'HOME-208-0803', '2026-05-20 14:01:17.222662+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581587, 359, 'HOME-208-0803', '2026-05-20 14:01:37.222574+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581589, 359, 'HOME-208-0803', '2026-05-20 14:01:57.222503+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581590, 359, 'HOME-208-0803', '2026-05-20 14:02:07.222732+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581591, 359, 'HOME-208-0803', '2026-05-20 14:02:17.22258+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581592, 359, 'HOME-208-0803', '2026-05-20 14:02:27.222799+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581595, 359, 'HOME-208-0803', '2026-05-20 14:02:57.223091+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581575, 359, 'HOME-208-0803', '2026-05-20 13:59:37.223262+00', 1, 'STABLE', '[{"x": 0.6908, "y": 0.6044, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581577, 359, 'HOME-208-0803', '2026-05-20 13:59:57.223294+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581584, 359, 'HOME-208-0803', '2026-05-20 14:01:07.223177+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581588, 359, 'HOME-208-0803', '2026-05-20 14:01:47.22318+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581593, 359, 'HOME-208-0803', '2026-05-20 14:02:37.223073+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581594, 359, 'HOME-208-0803', '2026-05-20 14:02:47.22286+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581596, 359, 'HOME-208-0803', '2026-05-20 14:03:07.222846+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581600, 359, 'HOME-208-0803', '2026-05-20 14:03:47.222863+00', 0, 'NONE', '[]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581601, 359, 'HOME-208-0803', '2026-05-20 14:03:57.22305+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581603, 359, 'HOME-208-0803', '2026-05-20 14:04:17.222687+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581605, 359, 'HOME-208-0803', '2026-05-20 14:04:37.222543+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581606, 359, 'HOME-208-0803', '2026-05-20 14:04:47.222787+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581609, 359, 'HOME-208-0803', '2026-05-20 14:05:17.222854+00', 1, 'STABLE', '[{"x": 0.5, "y": 0.55, "label": null, "zoneId": null, "confidence": null}]', '{}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581610, 359, 'HOME-208-0803', '2026-05-20 14:05:27.222655+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581611, 359, 'HOME-208-0803', '2026-05-20 14:05:37.222797+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581612, 359, 'HOME-208-0803', '2026-05-20 14:05:47.222723+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581617, 359, 'HOME-208-0803', '2026-05-20 14:06:37.22287+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581618, 359, 'HOME-208-0803', '2026-05-20 14:06:47.222632+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581620, 359, 'HOME-208-0803', '2026-05-20 14:07:07.22254+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581626, 359, 'HOME-208-0803', '2026-05-20 14:08:07.222503+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581635, 359, 'HOME-208-0803', '2026-05-20 14:09:37.2233+00', 1, 'WEAK', '[{"x": 0.6895, "y": 0.6326, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581638, 359, 'HOME-208-0803', '2026-05-20 14:10:07.222677+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581642, 359, 'HOME-208-0803', '2026-05-20 14:10:47.223199+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581644, 359, 'HOME-208-0803', '2026-05-20 14:11:07.222881+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581646, 359, 'HOME-208-0803', '2026-05-20 14:11:27.22283+00', 1, 'WEAK', '[{"x": 0.6174, "y": 0.5998, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581647, 359, 'HOME-208-0803', '2026-05-20 14:11:37.222878+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581648, 359, 'HOME-208-0803', '2026-05-20 14:11:47.222613+00', 0, 'NONE', '[]', '{2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581650, 359, 'HOME-208-0803', '2026-05-20 14:12:07.222676+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581654, 359, 'HOME-208-0803', '2026-05-20 14:12:47.222666+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581662, 359, 'HOME-208-0803', '2026-05-20 14:14:07.222709+00', 0, 'NONE', '[]', '{3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581663, 359, 'HOME-208-0803', '2026-05-20 14:14:17.22272+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581664, 359, 'HOME-208-0803', '2026-05-20 14:14:27.222521+00', 1, 'STABLE', '[{"x": 0.5714, "y": 0.5571, "label": null, "zoneId": null, "confidence": null}]', '{1,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581637, 359, 'HOME-208-0803', '2026-05-20 14:09:57.224134+00', 1, 'WEAK', '[{"x": 0.7292, "y": 0.6721, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581643, 359, 'HOME-208-0803', '2026-05-20 14:10:57.223363+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581651, 359, 'HOME-208-0803', '2026-05-20 14:12:17.222851+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581652, 359, 'HOME-208-0803', '2026-05-20 14:12:27.222802+00', 0, 'NONE', '[]', '{1,2,3,4,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581653, 359, 'HOME-208-0803', '2026-05-20 14:12:37.222911+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581655, 359, 'HOME-208-0803', '2026-05-20 14:12:57.222842+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581657, 359, 'HOME-208-0803', '2026-05-20 14:13:17.223134+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581658, 359, 'HOME-208-0803', '2026-05-20 14:13:27.222719+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581661, 359, 'HOME-208-0803', '2026-05-20 14:13:57.22306+00', 0, 'NONE', '[]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581665, 359, 'HOME-208-0803', '2026-05-20 14:14:37.222603+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581672, 360, 'HOME-208-0803', '2026-05-20 14:43:57.224599+00', 1, 'WEAK', '[{"x": 0.4836, "y": 0.5555, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581673, 360, 'HOME-208-0803', '2026-05-20 14:44:07.222604+00', 1, 'STABLE', '[{"x": 0.5164, "y": 0.5081, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581674, 360, 'HOME-208-0803', '2026-05-20 14:44:17.22266+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581675, 360, 'HOME-208-0803', '2026-05-20 14:44:27.223133+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581676, 360, 'HOME-208-0803', '2026-05-20 14:44:37.222643+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581677, 360, 'HOME-208-0803', '2026-05-20 14:44:47.222725+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581678, 360, 'HOME-208-0803', '2026-05-20 14:44:57.223126+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581679, 360, 'HOME-208-0803', '2026-05-20 14:45:07.222836+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581680, 360, 'HOME-208-0803', '2026-05-20 14:45:17.223058+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581681, 360, 'HOME-208-0803', '2026-05-20 14:45:27.222693+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581682, 360, 'HOME-208-0803', '2026-05-20 14:45:37.223041+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581683, 360, 'HOME-208-0803', '2026-05-20 14:45:47.222849+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581684, 360, 'HOME-208-0803', '2026-05-20 14:45:57.222915+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581685, 360, 'HOME-208-0803', '2026-05-20 14:46:07.222626+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581686, 360, 'HOME-208-0803', '2026-05-20 14:46:17.223607+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581687, 360, 'HOME-208-0803', '2026-05-20 14:46:27.222789+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581688, 360, 'HOME-208-0803', '2026-05-20 14:46:37.223109+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581689, 360, 'HOME-208-0803', '2026-05-20 14:46:47.222747+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581690, 360, 'HOME-208-0803', '2026-05-20 14:46:57.222499+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581691, 360, 'HOME-208-0803', '2026-05-20 14:47:07.22289+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581692, 360, 'HOME-208-0803', '2026-05-20 14:47:17.222711+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581693, 360, 'HOME-208-0803', '2026-05-20 14:47:27.222504+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581694, 360, 'HOME-208-0803', '2026-05-20 14:47:37.223003+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581695, 360, 'HOME-208-0803', '2026-05-20 14:47:47.225932+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581696, 360, 'HOME-208-0803', '2026-05-20 14:47:57.223162+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581697, 360, 'HOME-208-0803', '2026-05-20 14:48:07.222825+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581698, 360, 'HOME-208-0803', '2026-05-20 14:48:17.222931+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581699, 360, 'HOME-208-0803', '2026-05-20 14:48:27.223792+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581700, 360, 'HOME-208-0803', '2026-05-20 14:48:37.222953+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581701, 360, 'HOME-208-0803', '2026-05-20 14:48:47.223268+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581703, 360, 'HOME-208-0803', '2026-05-20 14:49:07.223299+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581709, 362, 'HOME-208-0803', '2026-05-20 14:50:27.223189+00', 1, 'STABLE', '[{"x": 0.5625, "y": 0.5701, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581710, 362, 'HOME-208-0803', '2026-05-20 14:50:37.223005+00', 1, 'STABLE', '[{"x": 0.5671, "y": 0.5831, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581711, 362, 'HOME-208-0803', '2026-05-20 14:50:47.222868+00', 1, 'STABLE', '[{"x": 0.6291, "y": 0.6271, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581712, 362, 'HOME-208-0803', '2026-05-20 14:50:57.222869+00', 1, 'STABLE', '[{"x": 0.6854, "y": 0.6196, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581718, 362, 'HOME-208-0803', '2026-05-20 14:51:57.222835+00', 1, 'STABLE', '[{"x": 0.633, "y": 0.5974, "label": null, "zoneId": null, "confidence": null}]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581720, 362, 'HOME-208-0803', '2026-05-20 14:52:17.222968+00', 1, 'STABLE', '[{"x": 0.6698, "y": 0.6179, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581721, 362, 'HOME-208-0803', '2026-05-20 14:52:27.222645+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581725, 362, 'HOME-208-0803', '2026-05-20 14:53:07.222589+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581727, 362, 'HOME-208-0803', '2026-05-20 14:53:27.222822+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581732, 362, 'HOME-208-0803', '2026-05-20 14:54:17.223747+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581733, 362, 'HOME-208-0803', '2026-05-20 14:54:27.222488+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581738, 362, 'HOME-208-0803', '2026-05-20 14:55:17.222796+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581740, 362, 'HOME-208-0803', '2026-05-20 14:55:37.222685+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581742, 362, 'HOME-208-0803', '2026-05-20 14:55:57.223022+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581743, 362, 'HOME-208-0803', '2026-05-20 14:56:07.222548+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581749, 362, 'HOME-208-0803', '2026-05-20 14:57:07.222815+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581752, 362, 'HOME-208-0803', '2026-05-20 14:57:37.222664+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581755, 362, 'HOME-208-0803', '2026-05-20 14:58:07.222665+00', 0, 'NONE', '[]', '{1,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581702, 360, 'HOME-208-0803', '2026-05-20 14:48:57.222838+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581706, 362, 'HOME-208-0803', '2026-05-20 14:49:57.222523+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581708, 362, 'HOME-208-0803', '2026-05-20 14:50:17.222676+00', 1, 'STABLE', '[{"x": 0.5616, "y": 0.5732, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581704, 360, 'HOME-208-0803', '2026-05-20 14:49:17.22268+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581705, 360, 'HOME-208-0803', '2026-05-20 14:49:27.222599+00', 1, 'STABLE', '[{"x": 0.5835, "y": 0.5921, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581707, 362, 'HOME-208-0803', '2026-05-20 14:50:07.223191+00', 1, 'WEAK', '[{"x": 0.538, "y": 0.5387, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581713, 362, 'HOME-208-0803', '2026-05-20 14:51:07.224492+00', 1, 'STABLE', '[{"x": 0.6896, "y": 0.59, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581714, 362, 'HOME-208-0803', '2026-05-20 14:51:17.223285+00', 1, 'STABLE', '[{"x": 0.7113, "y": 0.5944, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581715, 362, 'HOME-208-0803', '2026-05-20 14:51:27.222817+00', 1, 'STABLE', '[{"x": 0.61, "y": 0.5606, "label": null, "zoneId": null, "confidence": null}]', '{2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581716, 362, 'HOME-208-0803', '2026-05-20 14:51:37.222665+00', 1, 'STABLE', '[{"x": 0.5728, "y": 0.5851, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581717, 362, 'HOME-208-0803', '2026-05-20 14:51:47.223595+00', 1, 'STABLE', '[{"x": 0.5815, "y": 0.6224, "label": null, "zoneId": null, "confidence": null}]', '{2,3,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581719, 362, 'HOME-208-0803', '2026-05-20 14:52:07.223842+00', 1, 'STABLE', '[{"x": 0.657, "y": 0.6005, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581722, 362, 'HOME-208-0803', '2026-05-20 14:52:37.222809+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581723, 362, 'HOME-208-0803', '2026-05-20 14:52:47.223472+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581724, 362, 'HOME-208-0803', '2026-05-20 14:52:57.223254+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581729, 362, 'HOME-208-0803', '2026-05-20 14:53:47.223008+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581730, 362, 'HOME-208-0803', '2026-05-20 14:53:57.222991+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581731, 362, 'HOME-208-0803', '2026-05-20 14:54:07.223037+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581734, 362, 'HOME-208-0803', '2026-05-20 14:54:37.222741+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581736, 362, 'HOME-208-0803', '2026-05-20 14:54:57.222856+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581739, 362, 'HOME-208-0803', '2026-05-20 14:55:27.22307+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581745, 362, 'HOME-208-0803', '2026-05-20 14:56:27.222742+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581746, 362, 'HOME-208-0803', '2026-05-20 14:56:37.22306+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581756, 362, 'HOME-208-0803', '2026-05-20 14:58:17.222569+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581760, 362, 'HOME-208-0803', '2026-05-20 14:58:57.223692+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581762, 362, 'HOME-208-0803', '2026-05-20 14:59:17.222555+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581764, 362, 'HOME-208-0803', '2026-05-20 14:59:37.222688+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581766, 362, 'HOME-208-0803', '2026-05-20 14:59:57.222569+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581769, 362, 'HOME-208-0803', '2026-05-20 15:00:27.222928+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581770, 362, 'HOME-208-0803', '2026-05-20 15:00:37.222696+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581771, 362, 'HOME-208-0803', '2026-05-20 15:00:47.222991+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581776, 362, 'HOME-208-0803', '2026-05-20 15:01:37.222467+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581777, 362, 'HOME-208-0803', '2026-05-20 15:01:47.222904+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581781, 362, 'HOME-208-0803', '2026-05-20 15:02:27.222541+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581784, 362, 'HOME-208-0803', '2026-05-20 15:02:57.222524+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581786, 362, 'HOME-208-0803', '2026-05-20 15:03:17.222555+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581789, 362, 'HOME-208-0803', '2026-05-20 15:03:47.222804+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581793, 362, 'HOME-208-0803', '2026-05-20 15:04:27.222667+00', 1, 'STABLE', '[{"x": 0.6404, "y": 0.6231, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581794, 362, 'HOME-208-0803', '2026-05-20 15:04:37.222828+00', 1, 'STABLE', '[{"x": 0.5622, "y": 0.5811, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581774, 362, 'HOME-208-0803', '2026-05-20 15:01:17.223986+00', 1, 'STABLE', '[{"x": 0.6385, "y": 0.6173, "label": null, "zoneId": null, "confidence": null}]', '{1,2,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581780, 362, 'HOME-208-0803', '2026-05-20 15:02:17.222862+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581785, 362, 'HOME-208-0803', '2026-05-20 15:03:07.223015+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581787, 362, 'HOME-208-0803', '2026-05-20 15:03:27.223012+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581788, 362, 'HOME-208-0803', '2026-05-20 15:03:37.223245+00', 0, 'NONE', '[]', '{1,2,3,4,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581790, 362, 'HOME-208-0803', '2026-05-20 15:03:57.222518+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581791, 362, 'HOME-208-0803', '2026-05-20 15:04:07.22258+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581792, 362, 'HOME-208-0803', '2026-05-20 15:04:17.222925+00', 1, 'STABLE', '[{"x": 0.5616, "y": 0.564, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581795, 362, 'HOME-208-0803', '2026-05-20 15:04:47.225987+00', 1, 'STABLE', '[{"x": 0.5439, "y": 0.6109, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581796, 362, 'HOME-208-0803', '2026-05-20 15:04:57.223138+00', 1, 'STABLE', '[{"x": 0.6635, "y": 0.6302, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581797, 362, 'HOME-208-0803', '2026-05-20 15:05:07.223035+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581799, 362, 'HOME-208-0803', '2026-05-20 15:05:27.223496+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581800, 362, 'HOME-208-0803', '2026-05-20 15:05:37.223166+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581802, 362, 'HOME-208-0803', '2026-05-20 15:05:57.223024+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581804, 362, 'HOME-208-0803', '2026-05-20 15:06:17.222977+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581805, 362, 'HOME-208-0803', '2026-05-20 15:06:27.22289+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581806, 362, 'HOME-208-0803', '2026-05-20 15:06:37.222913+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581812, 362, 'HOME-208-0803', '2026-05-20 15:07:37.222751+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581816, 362, 'HOME-208-0803', '2026-05-20 15:08:17.222506+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581817, 362, 'HOME-208-0803', '2026-05-20 15:08:27.222565+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581819, 362, 'HOME-208-0803', '2026-05-20 15:08:47.222675+00', 0, 'NONE', '[]', '{1,2,3,4,5,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581822, 362, 'HOME-208-0803', '2026-05-20 15:09:17.222933+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581824, 362, 'HOME-208-0803', '2026-05-20 15:09:37.222988+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581825, 362, 'HOME-208-0803', '2026-05-20 15:09:47.222607+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581826, 362, 'HOME-208-0803', '2026-05-20 15:09:57.223878+00', 0, 'NONE', '[]', '{1,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581827, 362, 'HOME-208-0803', '2026-05-20 15:10:07.222865+00', 1, 'STABLE', '[{"x": 0.6393, "y": 0.6179, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581828, 362, 'HOME-208-0803', '2026-05-20 15:10:17.223035+00', 1, 'STABLE', '[{"x": 0.6, "y": 0.6081, "label": null, "zoneId": null, "confidence": null}]', '{1,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581829, 362, 'HOME-208-0803', '2026-05-20 15:10:27.2244+00', 1, 'STABLE', '[{"x": 0.5492, "y": 0.5984, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581830, 362, 'HOME-208-0803', '2026-05-20 15:10:37.223097+00', 1, 'STABLE', '[{"x": 0.5452, "y": 0.6124, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581831, 362, 'HOME-208-0803', '2026-05-20 15:10:47.223033+00', 1, 'STABLE', '[{"x": 0.6634, "y": 0.6342, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581832, 362, 'HOME-208-0803', '2026-05-20 15:10:57.223155+00', 1, 'STABLE', '[{"x": 0.7206, "y": 0.6147, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581833, 362, 'HOME-208-0803', '2026-05-20 15:11:07.222815+00', 1, 'STABLE', '[{"x": 0.6982, "y": 0.6076, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581834, 362, 'HOME-208-0803', '2026-05-20 15:11:17.223061+00', 1, 'STABLE', '[{"x": 0.7167, "y": 0.6051, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581835, 362, 'HOME-208-0803', '2026-05-20 15:11:27.223072+00', 1, 'STABLE', '[{"x": 0.5804, "y": 0.5488, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581836, 362, 'HOME-208-0803', '2026-05-20 15:11:37.222784+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581837, 362, 'HOME-208-0803', '2026-05-20 15:11:47.222736+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581838, 362, 'HOME-208-0803', '2026-05-20 15:11:57.223141+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581839, 362, 'HOME-208-0803', '2026-05-20 15:12:07.223262+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581840, 362, 'HOME-208-0803', '2026-05-20 15:12:17.222293+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581847, 363, 'HOME-208-0803', '2026-05-20 15:29:31.128274+00', 1, 'STABLE', '[{"x": 0.4919, "y": 0.794, "label": null, "zoneId": null, "confidence": null}]', '{1,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581861, 363, 'HOME-208-0803', '2026-05-20 15:31:51.128488+00', 1, 'STABLE', '[{"x": 0.6149, "y": 0.6866, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581864, 363, 'HOME-208-0803', '2026-05-20 15:32:21.127732+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581866, 363, 'HOME-208-0803', '2026-05-20 15:32:41.127842+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581868, 363, 'HOME-208-0803', '2026-05-20 15:33:01.127882+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581872, 363, 'HOME-208-0803', '2026-05-20 15:33:41.128331+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581874, 363, 'HOME-208-0803', '2026-05-20 15:34:01.127373+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581875, 363, 'HOME-208-0803', '2026-05-20 15:34:11.127333+00', 0, 'NONE', '[]', '{2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581877, 363, 'HOME-208-0803', '2026-05-20 15:34:31.127115+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581878, 363, 'HOME-208-0803', '2026-05-20 15:34:41.128126+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581880, 363, 'HOME-208-0803', '2026-05-20 15:35:01.127328+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581882, 363, 'HOME-208-0803', '2026-05-20 15:35:21.127073+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581884, 363, 'HOME-208-0803', '2026-05-20 15:35:41.127173+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581885, 363, 'HOME-208-0803', '2026-05-20 15:35:51.127048+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581887, 363, 'HOME-208-0803', '2026-05-20 15:36:11.127064+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581888, 363, 'HOME-208-0803', '2026-05-20 15:36:21.127319+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581894, 363, 'HOME-208-0803', '2026-05-20 15:37:21.127364+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581900, 363, 'HOME-208-0803', '2026-05-20 15:38:21.127321+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581902, 363, 'HOME-208-0803', '2026-05-20 15:38:41.127662+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581906, 363, 'HOME-208-0803', '2026-05-20 15:39:21.126741+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581913, 363, 'HOME-208-0803', '2026-05-20 15:40:31.126629+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581863, 363, 'HOME-208-0803', '2026-05-20 15:32:11.127366+00', 1, 'STABLE', '[{"x": 0.5342, "y": 0.8042, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581871, 363, 'HOME-208-0803', '2026-05-20 15:33:31.127251+00', 1, 'STABLE', '[{"x": 0.5328, "y": 0.8037, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581881, 363, 'HOME-208-0803', '2026-05-20 15:35:11.127184+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581883, 363, 'HOME-208-0803', '2026-05-20 15:35:31.127117+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581886, 363, 'HOME-208-0803', '2026-05-20 15:36:01.127211+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581889, 363, 'HOME-208-0803', '2026-05-20 15:36:31.127095+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581890, 363, 'HOME-208-0803', '2026-05-20 15:36:41.126745+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581891, 363, 'HOME-208-0803', '2026-05-20 15:36:51.126947+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581895, 363, 'HOME-208-0803', '2026-05-20 15:37:31.127108+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581896, 363, 'HOME-208-0803', '2026-05-20 15:37:41.126913+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581903, 363, 'HOME-208-0803', '2026-05-20 15:38:51.126866+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581904, 363, 'HOME-208-0803', '2026-05-20 15:39:01.126923+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581910, 363, 'HOME-208-0803', '2026-05-20 15:40:01.126734+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581911, 363, 'HOME-208-0803', '2026-05-20 15:40:11.126609+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581915, 363, 'HOME-208-0803', '2026-05-20 15:40:51.126893+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581916, 363, 'HOME-208-0803', '2026-05-20 15:41:01.126729+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581918, 363, 'HOME-208-0803', '2026-05-20 15:41:21.126634+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581919, 363, 'HOME-208-0803', '2026-05-20 15:41:31.126927+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581921, 363, 'HOME-208-0803', '2026-05-20 15:41:51.126956+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581922, 363, 'HOME-208-0803', '2026-05-20 15:42:01.126864+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581925, 363, 'HOME-208-0803', '2026-05-20 15:42:31.127166+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581926, 363, 'HOME-208-0803', '2026-05-20 15:42:41.126923+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581867, 363, 'HOME-208-0803', '2026-05-20 15:32:51.127571+00', 1, 'STABLE', '[{"x": 0.4123, "y": 0.7287, "label": null, "zoneId": null, "confidence": null}]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581869, 363, 'HOME-208-0803', '2026-05-20 15:33:11.12743+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581870, 363, 'HOME-208-0803', '2026-05-20 15:33:21.127384+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581873, 363, 'HOME-208-0803', '2026-05-20 15:33:51.127446+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581876, 363, 'HOME-208-0803', '2026-05-20 15:34:21.127311+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581879, 363, 'HOME-208-0803', '2026-05-20 15:34:51.127201+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581892, 363, 'HOME-208-0803', '2026-05-20 15:37:01.127252+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581893, 363, 'HOME-208-0803', '2026-05-20 15:37:11.127139+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581897, 363, 'HOME-208-0803', '2026-05-20 15:37:51.127479+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581898, 363, 'HOME-208-0803', '2026-05-20 15:38:01.127155+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581899, 363, 'HOME-208-0803', '2026-05-20 15:38:11.127198+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581901, 363, 'HOME-208-0803', '2026-05-20 15:38:31.126826+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581905, 363, 'HOME-208-0803', '2026-05-20 15:39:11.126968+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581907, 363, 'HOME-208-0803', '2026-05-20 15:39:31.127051+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581908, 363, 'HOME-208-0803', '2026-05-20 15:39:41.127705+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581909, 363, 'HOME-208-0803', '2026-05-20 15:39:51.12698+00', 0, 'NONE', '[]', '{1,2,3,4,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581912, 363, 'HOME-208-0803', '2026-05-20 15:40:21.127017+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581914, 363, 'HOME-208-0803', '2026-05-20 15:40:41.127424+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581917, 363, 'HOME-208-0803', '2026-05-20 15:41:11.126813+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581920, 363, 'HOME-208-0803', '2026-05-20 15:41:41.126844+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581923, 363, 'HOME-208-0803', '2026-05-20 15:42:11.126906+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581924, 363, 'HOME-208-0803', '2026-05-20 15:42:21.127049+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,7,8}');
INSERT INTO public.incident_occupancy_snapshot VALUES (3581927, 363, 'HOME-208-0803', '2026-05-20 15:42:51.126691+00', 0, 'NONE', '[]', '{1,2,3,4,5,6,8}');


--
-- Data for Name: rpi_device; Type: TABLE DATA; Schema: public; Owner: -
--

INSERT INTO public.rpi_device VALUES ('A1:23', 'HOME-55-0101', '2026-05-11 01:20:05.387716+00', NULL);
INSERT INTO public.rpi_device VALUES ('RPI-B5F1H1', 'B5F1H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:04:58.668879+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F2H1', 'B5F2H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:17:14.038635+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F3H1', 'B5F3H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:13:56.864961+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F4H1', 'B5F4H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:09:50.902988+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F1H1', 'B8F1H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:50:52.678757+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F2H1', 'B8F2H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:34:29.966617+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F3H1', 'B8F3H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:52:13.704002+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F4H1', 'B8F4H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:00:30.246039+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F5H1', 'B8F5H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:43:06.216657+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F6H1', 'B8F6H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:56:56.812207+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F7H1', 'B8F7H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:30:56.519395+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F1H1', 'B10F1H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:43:25.733671+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F2H1', 'B10F2H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:45:28.001666+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F3H1', 'B10F3H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:33:15.339741+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F4H1', 'B10F4H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:15:46.237324+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F5H1', 'B10F5H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:14:52.148048+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F6H1', 'B10F6H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:07:31.514864+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F7H1', 'B10F7H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:07:48.36241+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F8H1', 'B10F8H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:46:26.292591+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F9H1', 'B10F9H1', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:55:47.505034+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F1H2', 'B5F1H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:41:10.159886+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F2H2', 'B5F2H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:13:03.808469+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F3H2', 'B5F3H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:35:27.362317+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F4H2', 'B5F4H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:57:54.137564+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F1H2', 'B8F1H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:48:18.163896+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F2H2', 'B8F2H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:16:56.496097+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F3H2', 'B8F3H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:39:47.417233+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F4H2', 'B8F4H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:04:40.309909+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F5H2', 'B8F5H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:04:39.787676+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F6H2', 'B8F6H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:22:17.765868+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F7H2', 'B8F7H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:26:22.628027+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F1H2', 'B10F1H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:51:12.82426+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F2H2', 'B10F2H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:24:02.477735+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F3H2', 'B10F3H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:37:32.118364+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F4H2', 'B10F4H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:13:50.956312+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F5H2', 'B10F5H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:01:59.408287+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F6H2', 'B10F6H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:28:17.669666+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F7H2', 'B10F7H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:56:26.395825+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F8H2', 'B10F8H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:10:06.30204+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F9H2', 'B10F9H2', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:24:56.887835+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F1H3', 'B5F1H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:59:55.743843+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F2H3', 'B5F2H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:50:32.893012+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F3H3', 'B5F3H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:03:55.683531+00');
INSERT INTO public.rpi_device VALUES ('RPI-B5F4H3', 'B5F4H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:43:07.166208+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F1H3', 'B8F1H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:06:38.517924+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F2H3', 'B8F2H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:38:48.774344+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F3H3', 'B8F3H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:25:37.654663+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F4H3', 'B8F4H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:22:37.917981+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F5H3', 'B8F5H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:24:27.074855+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F6H3', 'B8F6H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:33:03.643915+00');
INSERT INTO public.rpi_device VALUES ('RPI-B8F7H3', 'B8F7H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:40:13.134897+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F1H3', 'B10F1H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:45:14.446264+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F2H3', 'B10F2H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:58:35.438618+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F3H3', 'B10F3H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:02:38.262993+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F4H3', 'B10F4H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:18:58.508025+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F5H3', 'B10F5H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:03:52.837445+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F6H3', 'B10F6H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 18:12:56.613434+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F7H3', 'B10F7H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:29:45.659158+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F8H3', 'B10F8H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:44:12.556042+00');
INSERT INTO public.rpi_device VALUES ('RPI-B10F9H3', 'B10F9H3', '2026-05-09 18:21:24.019543+00', '2026-05-09 17:28:21.195209+00');
INSERT INTO public.rpi_device VALUES ('RPI-MAC-d8:3a:1d:e1:2a:14', 'HOME-208-0104', '2026-05-20 11:56:03.756384+00', NULL);
INSERT INTO public.rpi_device VALUES ('RPI-MAC-d8:3a:1d:e1:2a:1a', 'HOME-208-0203', '2026-05-20 11:57:48.819797+00', NULL);
INSERT INTO public.rpi_device VALUES ('RPI-MAC-d8:3a:dd:e9:2d:84', 'HOME-208-0803', '2026-05-20 11:37:21.049239+00', '2026-05-20 15:40:12.737+00');


--
-- Name: baseline_baseline_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.baseline_baseline_id_seq', 1, false);


--
-- Name: building_building_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.building_building_id_seq', 1, false);


--
-- Name: floor_plan_floor_plan_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.floor_plan_floor_plan_id_seq', 1, false);


--
-- Name: incident_incident_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.incident_incident_id_seq', 1, false);


--
-- Name: incident_occupancy_snapshot_snapshot_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.incident_occupancy_snapshot_snapshot_id_seq', 1, false);


--
-- Name: baseline baseline_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.baseline
    ADD CONSTRAINT baseline_pkey PRIMARY KEY (baseline_id);


--
-- Name: building building_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.building
    ADD CONSTRAINT building_pkey PRIMARY KEY (building_id);


--
-- Name: esp_node esp_node_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.esp_node
    ADD CONSTRAINT esp_node_pkey PRIMARY KEY (home_id, esp_num);


--
-- Name: fire_sensor fire_sensor_home_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fire_sensor
    ADD CONSTRAINT fire_sensor_home_id_key UNIQUE (home_id);


--
-- Name: fire_sensor fire_sensor_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fire_sensor
    ADD CONSTRAINT fire_sensor_pkey PRIMARY KEY (serial_number);


--
-- Name: floor floor_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor
    ADD CONSTRAINT floor_pkey PRIMARY KEY (building_id, floor_number);


--
-- Name: floor_plan floor_plan_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor_plan
    ADD CONSTRAINT floor_plan_pkey PRIMARY KEY (floor_plan_id);


--
-- Name: flyway_schema_history flyway_schema_history_pk; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.flyway_schema_history
    ADD CONSTRAINT flyway_schema_history_pk PRIMARY KEY (installed_rank);


--
-- Name: home home_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.home
    ADD CONSTRAINT home_pkey PRIMARY KEY (home_id);


--
-- Name: incident_occupancy_snapshot incident_occupancy_snapshot_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_occupancy_snapshot
    ADD CONSTRAINT incident_occupancy_snapshot_pkey PRIMARY KEY (snapshot_id);


--
-- Name: incident incident_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident
    ADD CONSTRAINT incident_pkey PRIMARY KEY (incident_id);


--
-- Name: rpi_device rpi_device_home_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rpi_device
    ADD CONSTRAINT rpi_device_home_id_key UNIQUE (home_id);


--
-- Name: rpi_device rpi_device_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rpi_device
    ADD CONSTRAINT rpi_device_pkey PRIMARY KEY (rpi_device_id);


--
-- Name: baseline uq_baseline_home_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.baseline
    ADD CONSTRAINT uq_baseline_home_version UNIQUE (home_id, baseline_version);


--
-- Name: floor_plan uq_floor_plan_building_category_type; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor_plan
    ADD CONSTRAINT uq_floor_plan_building_category_type UNIQUE (building_id, category, type_code);


--
-- Name: home uq_home_building_floor_seq; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.home
    ADD CONSTRAINT uq_home_building_floor_seq UNIQUE (building_id, floor_number, home_seq);


--
-- Name: flyway_schema_history_s_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX flyway_schema_history_s_idx ON public.flyway_schema_history USING btree (success);


--
-- Name: idx_baseline_home_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_baseline_home_status ON public.baseline USING btree (home_id, status);


--
-- Name: idx_building_address; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_building_address ON public.building USING gin (address public.gin_trgm_ops);


--
-- Name: idx_building_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_building_name ON public.building USING gin (name public.gin_trgm_ops);


--
-- Name: idx_esp_node_home; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_esp_node_home ON public.esp_node USING btree (home_id);


--
-- Name: idx_floor_plan_building; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_floor_plan_building ON public.floor_plan USING btree (building_id);


--
-- Name: idx_floor_plan_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_floor_plan_category ON public.floor_plan USING btree (building_id, category);


--
-- Name: idx_floor_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_floor_plan_id ON public.floor USING btree (floor_plan_id);


--
-- Name: idx_home_building; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_home_building ON public.home USING btree (building_id);


--
-- Name: idx_home_building_floor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_home_building_floor ON public.home USING btree (building_id, floor_number);


--
-- Name: idx_home_plan_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_home_plan_id ON public.home USING btree (home_plan_id);


--
-- Name: idx_incident_building_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_incident_building_status ON public.incident USING btree (building_id, status);


--
-- Name: idx_incident_origin_home; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_incident_origin_home ON public.incident USING btree (origin_home_id);


--
-- Name: idx_incident_status_started; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_incident_status_started ON public.incident USING btree (status, started_at DESC);


--
-- Name: idx_ios_incident_home_snap; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ios_incident_home_snap ON public.incident_occupancy_snapshot USING btree (incident_id, home_id, snapshot_at DESC);


--
-- Name: idx_snapshot_incident_home_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snapshot_incident_home_time ON public.incident_occupancy_snapshot USING btree (incident_id, home_id, snapshot_at);


--
-- Name: uq_baseline_active_home; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_baseline_active_home ON public.baseline USING btree (home_id) WHERE ((status)::text = 'ACTIVE'::text);


--
-- Name: uq_baseline_active_per_home; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_baseline_active_per_home ON public.baseline USING btree (home_id) WHERE ((status)::text = 'ACTIVE'::text);


--
-- Name: uq_incident_active_per_building; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_incident_active_per_building ON public.incident USING btree (building_id) WHERE ((status)::text = 'ACTIVE'::text);


--
-- Name: baseline baseline_home_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.baseline
    ADD CONSTRAINT baseline_home_id_fkey FOREIGN KEY (home_id) REFERENCES public.home(home_id);


--
-- Name: esp_node esp_node_home_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.esp_node
    ADD CONSTRAINT esp_node_home_id_fkey FOREIGN KEY (home_id) REFERENCES public.home(home_id);


--
-- Name: fire_sensor fire_sensor_home_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fire_sensor
    ADD CONSTRAINT fire_sensor_home_id_fkey FOREIGN KEY (home_id) REFERENCES public.home(home_id);


--
-- Name: home fk_home_floor; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.home
    ADD CONSTRAINT fk_home_floor FOREIGN KEY (building_id, floor_number) REFERENCES public.floor(building_id, floor_number);


--
-- Name: floor floor_building_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor
    ADD CONSTRAINT floor_building_id_fkey FOREIGN KEY (building_id) REFERENCES public.building(building_id) ON DELETE CASCADE;


--
-- Name: floor floor_floor_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor
    ADD CONSTRAINT floor_floor_plan_id_fkey FOREIGN KEY (floor_plan_id) REFERENCES public.floor_plan(floor_plan_id);


--
-- Name: floor_plan floor_plan_building_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.floor_plan
    ADD CONSTRAINT floor_plan_building_id_fkey FOREIGN KEY (building_id) REFERENCES public.building(building_id);


--
-- Name: home home_building_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.home
    ADD CONSTRAINT home_building_id_fkey FOREIGN KEY (building_id) REFERENCES public.building(building_id);


--
-- Name: home home_home_plan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.home
    ADD CONSTRAINT home_home_plan_id_fkey FOREIGN KEY (home_plan_id) REFERENCES public.floor_plan(floor_plan_id);


--
-- Name: incident incident_building_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident
    ADD CONSTRAINT incident_building_id_fkey FOREIGN KEY (building_id) REFERENCES public.building(building_id);


--
-- Name: incident_occupancy_snapshot incident_occupancy_snapshot_home_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_occupancy_snapshot
    ADD CONSTRAINT incident_occupancy_snapshot_home_id_fkey FOREIGN KEY (home_id) REFERENCES public.home(home_id);


--
-- Name: incident_occupancy_snapshot incident_occupancy_snapshot_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_occupancy_snapshot
    ADD CONSTRAINT incident_occupancy_snapshot_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.incident(incident_id) ON DELETE CASCADE;


--
-- Name: incident incident_origin_home_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident
    ADD CONSTRAINT incident_origin_home_id_fkey FOREIGN KEY (origin_home_id) REFERENCES public.home(home_id);


--
-- Name: rpi_device rpi_device_home_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rpi_device
    ADD CONSTRAINT rpi_device_home_id_fkey FOREIGN KEY (home_id) REFERENCES public.home(home_id);


--
-- PostgreSQL database dump complete
--

\unrestrict dTo6gea2GJXmyIdNpTQaH0c52N3jbILSyRbGBEWHKiVuvXLpa1linNrJafytf49

