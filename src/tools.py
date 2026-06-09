from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
import re as _re
from datetime import date as _date, datetime as _datetime, timedelta as _timedelta
from functools import lru_cache
from typing import Any

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from langchain_core.tools import tool

from config import KAKAO_REST_API_KEY, NAVER_CLIENT_ID, NAVER_CLIENT_SECRET
from urls import URLS as _URLS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Coord:
    lat: float
    lon: float
    aliases: tuple[str, ...]


CAMPUS_COORDS: dict[str, Coord] = {
    "정문": Coord(36.3695, 127.3444, ("정문", "남문", "main gate", "충남대 정문")),
    "서문": Coord(36.3720, 127.3398, ("서문", "쪽문")),
    "동문": Coord(36.3718, 127.3498, ("동문",)),
    "북문": Coord(36.3760, 127.3448, ("북문",)),
    "중앙도서관": Coord(36.3724, 127.3455, ("중앙도서관", "도서관", "중도")),
    "공대": Coord(36.3710, 127.3478, ("공대", "공과대학", "공학대학", "공대1호관", "공학1호관", "공과대학1호관")),
    "충남대역": Coord(36.3664, 127.3390, ("충남대역", "지하철역", "역")),
    "학생회관": Coord(36.3718, 127.3440, ("학생회관",)),
    "문원강당": Coord(36.3735, 127.3462, ("문원강당", "강당")),
    "본부": Coord(36.3728, 127.3448, ("본부", "본관", "행정본부")),
    "농대": Coord(36.3745, 127.3420, ("농대", "농과대학", "농업생명과학대학")),
    "사범대": Coord(36.3730, 127.3470, ("사범대", "사범대학")),
    "인문대": Coord(36.3725, 127.3435, ("인문대", "인문대학")),
    "경상대": Coord(36.3715, 127.3460, ("경상대", "경상대학")),
    "자연대": Coord(36.3738, 127.3480, ("자연대", "자연과학대학")),
    "생활관": Coord(36.3750, 127.3455, ("생활관", "기숙사")),
}

_ALIAS_MAP: dict[str, str] = {
    alias.lower(): key
    for key, coord in CAMPUS_COORDS.items()
    for alias in coord.aliases
}

WALKING_SPEED_MPS: float = 1.2

CNU_CENTER = Coord(lat=36.3700, lon=127.3445, aliases=())  # 충남대학교 중심부 기준 좌표
_GEOCODE_RADIUS_M = 3000  # Kakao geocoding 탐색 반경 (m)

_HTML_TAG_RE = __import__("re").compile(r"<[^>]+>")
_html_unescape = __import__("html").unescape


def _strip_html(text: str) -> str:
    return _html_unescape(_HTML_TAG_RE.sub("", text)).strip()


@lru_cache(maxsize=128)
def _geocode_kakao(name: str) -> tuple[str, Coord] | None:
    """Kakao 키워드 검색으로 장소 좌표를 조회. 충남대 반경 3km 우선, 없으면 전국 재시도."""
    if not KAKAO_REST_API_KEY:
        return None
    headers = {"Authorization": f"KakaoAK {KAKAO_REST_API_KEY}"}
    param_candidates = [
        {"query": name, "x": CNU_CENTER.lon, "y": CNU_CENTER.lat,
         "radius": _GEOCODE_RADIUS_M, "size": 1},
        {"query": name, "size": 1},  # 반경 내 결과 없을 때 전국 fallback
    ]
    for params in param_candidates:
        try:
            resp = requests.get(
                "https://dapi.kakao.com/v2/local/search/keyword.json",
                headers=headers, params=params, timeout=5,
            )
        except requests.RequestException:
            return None
        if resp.status_code >= 400:
            return None
        docs = resp.json().get("documents", [])
        if docs:
            doc = docs[0]
            lon, lat = float(doc["x"]), float(doc["y"])
            place_name = doc.get("place_name", name)
            logger.debug("_geocode_kakao | %r → %r (%.6f, %.6f)", name, place_name, lat, lon)
            return place_name, Coord(lat=lat, lon=lon, aliases=())
    return None


def resolve_location(name: str) -> tuple[str, Coord] | None:
    name_stripped = name.strip().lower()
    for key in CAMPUS_COORDS:
        if key.lower() == name_stripped:
            return key, CAMPUS_COORDS[key]
    canonical = _ALIAS_MAP.get(name_stripped)
    if canonical:
        return canonical, CAMPUS_COORDS[canonical]
    return _geocode_kakao(name.strip())


def _haversine_meters(a: Coord, b: Coord) -> float:
    R = 6_371_000.0
    lat1, lon1 = math.radians(a.lat), math.radians(a.lon)
    lat2, lon2 = math.radians(b.lat), math.radians(b.lon)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


@dataclass
class RouteResult:
    origin: str
    destination: str
    distance_meters: float
    walking_minutes: float
    note: str

    def to_text(self) -> str:
        if self.walking_minutes < 0:
            return f"경로 계산 실패: {self.note}"
        return (
            f"{self.origin}에서 {self.destination}까지 "
            f"도보 약 {self.walking_minutes:.0f}분 예상 "
            f"(직선거리 약 {self.distance_meters:.0f}m). {self.note}"
        )


@dataclass
class PlacesResult:
    query: str
    location: str
    places: list[dict[str, Any]] = field(default_factory=list)
    source: str = "naver"
    note: str = ""

    def to_text(self) -> str:
        if not self.places:
            return f"'{self.query}' 관련 장소를 찾지 못했습니다. ({self.note})"
        lines = [f"[외부 장소 검색 결과: '{self.query}' @ {self.location}]"]
        for i, p in enumerate(self.places, 1):
            name = _strip_html(p.get("title", ""))
            category = p.get("category", "")
            address = p.get("roadAddress") or p.get("address", "")
            lines.append(f"{i}. {name} — {category} / {address}")
        lines.append(f"(출처: Naver Local Search, {self.note})")
        return "\n".join(lines)


@dataclass
class WebSearchResult:
    query: str
    search_type: str
    items: list[dict[str, Any]] = field(default_factory=list)
    source: str = "naver"
    note: str = ""

    def to_text(self) -> str:
        label = "뉴스" if self.search_type == "news" else "웹 문서"
        if not self.items:
            return f"'{self.query}' 관련 {label} 검색 결과가 없습니다. ({self.note})"
        lines = [f"[외부 {label} 검색 결과: '{self.query}']"]
        for i, item in enumerate(self.items, 1):
            title = _strip_html(item.get("title", ""))
            description = _strip_html(item.get("description", ""))
            link = item.get("originallink") or item.get("link", "")
            pub_date = item.get("pubDate", "")
            date_str = f" ({pub_date})" if pub_date else ""
            desc_str = f" — {description}" if description else ""
            link_str = f" ({link})" if link else ""
            lines.append(f"{i}. {title}{date_str}{desc_str}{link_str}")
        lines.append(f"(출처: Naver, {self.note})")
        return "\n".join(lines)


@dataclass
class MenuResult:
    date_str: str
    meals: dict[str, dict[str, list[str]]]
    note: str = ""

    def to_text(self) -> str:
        if not self.meals:
            return "식단 정보를 찾을 수 없습니다."
        lines = ["[충남대학교 식단]"]
        for meal_type, cafeterias in self.meals.items():
            lines.append(f"\n◆ {meal_type}")
            for cafe, items in cafeterias.items():
                if items:
                    lines.append(f"  {cafe}: " + " / ".join(items))
                else:
                    lines.append(f"  {cafe}: 운영안함")
        if self.note:
            lines.append(f"\n({self.note})")
        return "\n".join(lines)


@tool
def route_time_tool(origin: str, destination: str) -> str:
    """두 위치 사이의 도보 이동 시간을 계산합니다. args: origin='출발지', destination='목적지'
    origin: 출발지 건물·장소명 (예: 정문, 중앙도서관, 제1학생회관, 공대)
    destination: 목적지 건물·장소명 (nearby_places_tool 결과의 실제 상호명 사용)
    하드코딩되지 않은 장소는 Naver 지도 API로 자동 조회합니다."""
    logger.debug("route_time_tool | IN  origin=%r  destination=%r", origin, destination)

    origin_resolved = resolve_location(origin)
    if origin_resolved is None:
        logger.warning("route_time_tool | origin %r 위치 조회 실패", origin)
        return RouteResult(
            origin=origin, destination=destination,
            distance_meters=0, walking_minutes=-1,
            note=f"'{origin}'을(를) 캠퍼스 위치 목록 및 외부 검색에서 찾을 수 없습니다.",
        ).to_text()

    destination_resolved = resolve_location(destination)
    if destination_resolved is None:
        logger.warning("route_time_tool | destination %r 위치 조회 실패", destination)
        return RouteResult(
            origin=origin, destination=destination,
            distance_meters=0, walking_minutes=-1,
            note=f"'{destination}'을(를) 캠퍼스 위치 목록 및 외부 검색에서 찾을 수 없습니다.",
        ).to_text()

    origin_name, origin_coord = origin_resolved
    dest_name, dest_coord = destination_resolved
    distance = _haversine_meters(origin_coord, dest_coord)
    walking_minutes = (distance * 1.3) / WALKING_SPEED_MPS / 60

    logger.debug(
        "route_time_tool | resolved %r(%s)→%r(%s)  dist=%.0fm  walk=%.1fmin",
        origin_name, origin_coord, dest_name, dest_coord, distance, walking_minutes,
    )
    result = RouteResult(
        origin=origin_name, destination=dest_name,
        distance_meters=round(distance),
        walking_minutes=round(walking_minutes, 1),
        note="직선거리 기준 예상값이며 실제 경로에 따라 다를 수 있습니다.",
    ).to_text()
    logger.debug("route_time_tool | OUT  %r", result)
    return result


@tool
def nearby_places_tool(query: str, location: str = "충남대학교 정문") -> str:
    """충남대학교 주변 장소를 Kakao 로컬 검색으로 조회합니다. args: query='검색어'
    query: 검색어 (예: 카페, 편의점, 식당, 한식, 중식)
    location: 기준 위치 — CAMPUS_COORDS 항목 또는 장소명 (기본값: 충남대학교 정문)"""
    logger.debug("nearby_places_tool | IN  query=%r  location=%r", query, location)

    if not KAKAO_REST_API_KEY:
        logger.warning("nearby_places_tool | KAKAO_REST_API_KEY 미설정")
        return "KAKAO_REST_API_KEY 환경변수가 필요합니다."

    center_resolved = resolve_location(location)
    if center_resolved:
        loc_name, center_coord = center_resolved
        cx, cy = center_coord.lon, center_coord.lat
    else:
        loc_name, cx, cy = "충남대학교", CNU_CENTER.lon, CNU_CENTER.lat

    logger.debug("nearby_places_tool | center=%r (lon=%.6f, lat=%.6f)  query=%r", loc_name, cx, cy, query)

    try:
        resp = requests.get(
            "https://dapi.kakao.com/v2/local/search/keyword.json",
            headers={"Authorization": f"KakaoAK {KAKAO_REST_API_KEY}"},
            params={"query": query, "x": cx, "y": cy, "radius": 1500, "size": 5, "sort": "distance"},
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.warning("nearby_places_tool | 요청 실패: %s", exc)
        return f"장소 검색 요청 실패: {exc}"

    logger.debug("nearby_places_tool | HTTP %d", resp.status_code)
    if resp.status_code >= 400:
        logger.warning("nearby_places_tool | HTTP %d  body=%s", resp.status_code, resp.text[:200])
        return f"장소 검색 실패: HTTP {resp.status_code}"

    docs = resp.json().get("documents", [])
    logger.debug("nearby_places_tool | docs=%d  names=%s", len(docs), [d.get("place_name") for d in docs])

    if not docs:
        result = f"'{query}' 관련 장소를 {loc_name} 근처 1.5km 내에서 찾지 못했습니다."
        logger.debug("nearby_places_tool | OUT  no results")
        return result

    lines = [f"[{loc_name} 근처 '{query}' 검색 결과 (거리순, 반경 1.5km)]"]
    for i, doc in enumerate(docs, 1):
        name = doc.get("place_name", "")
        category = doc.get("category_name", "")
        address = doc.get("road_address_name") or doc.get("address_name", "")
        dist = doc.get("distance", "")
        dist_str = f" — {dist}m" if dist else ""
        addr_str = f" / {address}" if address else ""
        lines.append(f"{i}. {name}{dist_str}  ({category}){addr_str}")
    lines.append("(출처: Kakao 지도, 영업 여부는 방문 전 확인하세요.)")
    result = "\n".join(lines)
    logger.debug("nearby_places_tool | OUT  %r", result[:200])
    return result


@tool
def web_search_tool(query: str, search_type: str = "web") -> str:
    """Naver 검색으로 최신 뉴스나 웹 문서를 조회합니다.
    query: 검색어
    search_type: 'news'(최신 뉴스) 또는 'web'(웹 문서, 기본값)
    날씨·행사·최신 공지처럼 RAG에 없는 실시간 정보에 사용하세요."""
    logger.debug("web_search_tool | IN  query=%r  type=%r", query, search_type)

    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        logger.warning("web_search_tool | Naver API 키 미설정")
        return WebSearchResult(
            query=query, search_type=search_type, items=[], source="stub",
            note="NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수가 필요합니다.",
        ).to_text()

    endpoint = (
        "https://openapi.naver.com/v1/search/news.json"
        if search_type == "news"
        else "https://openapi.naver.com/v1/search/webkr.json"
    )
    logger.debug("web_search_tool | endpoint=%s", endpoint)

    try:
        response = requests.get(
            endpoint,
            headers={
                "X-Naver-Client-Id": NAVER_CLIENT_ID,
                "X-Naver-Client-Secret": NAVER_CLIENT_SECRET,
            },
            params={"query": query, "display": 5,
                    "sort": "date" if search_type == "news" else "sim"},
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.warning("web_search_tool | 요청 실패: %s", exc)
        return WebSearchResult(
            query=query, search_type=search_type, items=[], source="naver",
            note=f"Naver API 요청 실패: {exc}",
        ).to_text()

    logger.debug("web_search_tool | HTTP %d", response.status_code)
    if response.status_code >= 400:
        logger.warning("web_search_tool | HTTP 오류 %d  body=%s", response.status_code, response.text[:200])
        return WebSearchResult(
            query=query, search_type=search_type, items=[], source="naver",
            note=f"Naver API 오류 (HTTP {response.status_code})",
        ).to_text()

    items = response.json().get("items", [])
    logger.debug("web_search_tool | items=%d  titles=%s", len(items), [_strip_html(it.get("title", "")) for it in items])
    return WebSearchResult(
        query=query, search_type=search_type, items=items, source="naver",
        note="조회 시점 기준이며 내용은 변경될 수 있습니다.",
    ).to_text()


_RELATIVE_DATE_MAP: list[tuple[tuple[str, ...], int]] = [
    (("오늘", "today"), 0),
    (("내일", "tomorrow"), 1),
    (("어제", "yesterday"), -1),
    (("다음주", "다음 주", "nextweek", "next week"), 7),
    (("지난주", "지난 주", "lastweek", "last week"), -7),
    (("다음달", "다음 달", "nextmonth", "next month"), 30),
    (("지난달", "지난 달", "lastmonth", "last month"), -30),
]

_WEEKDAY_MAP: dict[str, int] = {
    "월": 0, "월요일": 0, "mon": 0, "monday": 0,
    "화": 1, "화요일": 1, "tue": 1, "tuesday": 1,
    "수": 2, "수요일": 2, "wed": 2, "wednesday": 2,
    "목": 3, "목요일": 3, "thu": 3, "thursday": 3,
    "금": 4, "금요일": 4, "fri": 4, "friday": 4,
    "토": 5, "토요일": 5, "sat": 5, "saturday": 5,
    "일": 6, "일요일": 6, "sun": 6, "sunday": 6,
}

_CNU_PUBLIC_HOLIDAYS_2026: frozenset[_date] = frozenset({
    _date(2026, 1, 1),   # 신정
    _date(2026, 2, 16),  # 설날 연휴
    _date(2026, 2, 17),  # 설날
    _date(2026, 2, 18),  # 설날 연휴
    _date(2026, 3, 1),   # 3·1절
    _date(2026, 3, 2),   # 대체공휴일
    _date(2026, 5, 1),   # 노동절
    _date(2026, 5, 5),   # 어린이날
    _date(2026, 5, 24),  # 부처님오신날
    _date(2026, 6, 3),   # 지방선거일
    _date(2026, 6, 6),   # 현충일
    _date(2026, 8, 15),  # 광복절
    _date(2026, 8, 17),  # 대체공휴일
    _date(2026, 9, 24),  # 추석 연휴
    _date(2026, 9, 25),  # 추석
    _date(2026, 9, 26),  # 추석 연휴
    _date(2026, 10, 3),  # 개천절
    _date(2026, 10, 5),  # 대체공휴일
    _date(2026, 10, 9),  # 한글날
    _date(2026, 12, 25), # 기독탄신일
})

_STUDENT_UNION_1_MENU: dict[str, dict[str, int]] = {
    "라면&간식": {
        "라면": 2500, "떡만두라면": 3000, "해장라면": 3000,
        "치즈라면": 3000, "부대라면": 4000, "김밥": 3000, "공기밥": 500,
    },
    "양식": {
        "등심왕돈까스": 5500, "눈꽃치즈돈까스": 6000, "파채돈까스": 6000,
        "돈까스&파스타": 6500, "닭다리살스테이크": 6000, "파닭스테이크": 6500,
        "베이컨로제파스타": 5800,
    },
    "스낵": {
        "버터김치별달알밥": 5600, "버터김치치즈알밥": 6500, "치즈 토핑": 1000,
        "소불고기 토핑": 2000, "떡갈비 토핑": 1000, "감자고로케 토핑": 1000,
        "날치알 토핑": 1000, "구운계란 토핑": 500, "컵버터감자칩": 2000,
    },
    "한식": {
        "비빔밥": 7000, "묵은지김치찌개": 5800, "부대햄플러스김치찌개": 6800,
        "우삼겹된장찌개": 6600, "별달소고기국밥": 7000, "뚝배기닭갈비덮밥": 5800,
        "치즈 추가": 1500, "구운계란 2개": 1000, "공기밥": 500,
    },
    "일식": {
        "얼큰순두부우동국밥": 6300, "매운부타동고기덮밥": 7500, "고소한카레덮밥": 5800,
        "부타동고기덮밥": 5800, "치킨가라아게마요": 6500, "세곱빼기생우동": 6500,
        "매운속풀이해장우동": 5300, "가스오부시생우동": 5000, "마제소바": 6000,
        "1L치킨포케샐러드": 6800, "1/2우동+주먹밥+가라아게4p": 7500,
        "꼬치어묵2p+생우동": 6500, "컵가라아게4p": 2000, "1/2우동": 3500, "주먹밥 2개": 1500,
    },
    "중식": {
        "차돌온면": 6500, "매운차돌온면": 6500, "온국밥": 6500, "매운온국밥": 6500,
        "비빔면": 5800, "냉면": 5800, "마라맛": 500, "공기밥": 500,
    },
}


def _resolve_relative_date(date_str: str) -> str:
    """상대 날짜 표현을 YYYY.MM.DD 절대 날짜로 변환."""
    normalized = date_str.strip().lower().replace(" ", "")
    today = _date.today()
    for keywords, delta in _RELATIVE_DATE_MAP:
        if any(normalized == kw.replace(" ", "") for kw in keywords):
            return (today + _timedelta(days=delta)).strftime("%Y.%m.%d")
    # "다음주 X요일" / "지난주 X요일" 패턴
    this_monday = today - _timedelta(days=today.weekday())
    for prefix, week_offset in [("이번주", 0), ("다음주", 1), ("지난주", -1)]:
        if normalized.startswith(prefix):
            suffix = normalized[len(prefix):]
            if suffix in _WEEKDAY_MAP:
                target = this_monday + _timedelta(weeks=week_offset, days=_WEEKDAY_MAP[suffix])
                return target.strftime("%Y.%m.%d")
    return date_str


def _build_student_union_1_text(dt: _date) -> str:
    if dt.weekday() >= 5 or dt in _CNU_PUBLIC_HOLIDAYS_2026:
        reason = "주말" if dt.weekday() >= 5 else "공휴일"
        return f"\n[1학생회관] {reason}에는 운영하지 않습니다."
    lines = ["\n[1학생회관 상시 메뉴 (평일 운영 / 날짜 무관 고정 메뉴)]"]
    for section, items in _STUDENT_UNION_1_MENU.items():
        lines.append(f"\n◆ {section}")
        for name, price in items.items():
            lines.append(f"  {name}: {price:,}원")
    return "\n".join(lines)


_DORM_MEAL_MAP = {"아침": "조식", "점심": "중식", "저녁": "석식"}
_ALLERGEN_RE = _re.compile(r"\s+[\d,]+$")
_ORIGIN_RE = _re.compile(r"\[.*?\]")
_KOREAN_RE = _re.compile(r"[가-힣]")
_SECTION_RE = _re.compile(r"^메인[AC]")


def _fetch_dorm_menu(date_str: str) -> dict[str, dict[str, list[str]]]:
    """생활관 식단 크롤링. date_str은 YYYY.MM.DD 형식."""
    dt_hyphen = date_str.replace(".", "-")
    url = f"https://dorm.cnu.ac.kr/html/kr/sub04/sub04_040301.html?dt={dt_hyphen}#tab"
    logger.debug("_fetch_dorm_menu | GET %s", url)
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; CNU-chatbot/1.0)"}, timeout=10)
    except requests.RequestException as exc:
        logger.warning("_fetch_dorm_menu | 요청 실패: %s", exc)
        return {}
    if resp.status_code >= 400:
        logger.warning("_fetch_dorm_menu | HTTP %d", resp.status_code)
        return {}

    resp.encoding = "utf-8"
    soup = BeautifulSoup(resp.text, "html.parser")
    table = soup.find("table", class_="diet_table")
    if not table:
        logger.warning("_fetch_dorm_menu | diet_table 없음")
        return {}

    headers = [th.get_text(strip=True) for th in table.find("thead").find_all("th")]
    tds = table.find("tbody").find("tr").find_all("td")

    result: dict[str, dict[str, list[str]]] = {}
    for col_idx, header in enumerate(headers):
        meal_ko = _DORM_MEAL_MAP.get(header)
        if not meal_ko or col_idx >= len(tds):
            continue
        td = tds[col_idx]
        section_a: list[str] = []
        section_c: list[str] = []
        current: list[str] = section_a  # 첫 섹션은 메인A

        for line in td.get_text("\n").split("\n"):
            line = line.strip()
            if not line:
                continue
            if not _KOREAN_RE.search(line):
                continue
            if _SECTION_RE.match(line):
                # 메인A 이후 → 메인C 전환
                if "C" in line:
                    current = section_c
                else:
                    current = section_a
                continue
            line = _ALLERGEN_RE.sub("", line)
            line = _ORIGIN_RE.sub("", line).strip()
            if line and _KOREAN_RE.search(line):
                current.append(line)

        result[meal_ko] = {
            "생활관(메인A)": section_a,
            "생활관(메인C)": section_c,
        }

    logger.debug("_fetch_dorm_menu | 파싱 완료 meals=%s", list(result.keys()))
    return result


@tool
def cnu_menu_tool(date_str: str = "", meal_type: str = "") -> str:
    """충남대학교 교내 식당 및 생활관의 오늘 또는 특정 날짜 식단을 조회합니다.
    date_str: 조회할 날짜 (YYYY.MM.DD 형식, 빈 문자열이면 오늘)
    meal_type: 조식 / 중식 / 석식 중 하나, 빈 문자열이면 전체 반환"""
    if not date_str:
        date_str = _date.today().strftime("%Y.%m.%d")

    date_str = _resolve_relative_date(date_str)

    logger.debug("cnu_menu_tool | IN  date=%r  meal_type=%r", date_str, meal_type)

    try:
        response = requests.post(
            "https://mobileadmin.cnu.ac.kr/food/index.jsp",
            data={
                "searchYmd": date_str,
                "searchLang": "OCL04.10",
                "searchView": "cafeteria",
                "searchCafeteria": "OCL03.02",
            },
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.warning("cnu_menu_tool | 요청 실패: %s", exc)
        return MenuResult(date_str=date_str, meals={}, note=f"식단 조회 실패: {exc}").to_text()

    logger.debug("cnu_menu_tool | HTTP %d  content-length=%d", response.status_code, len(response.content))
    if response.status_code >= 400:
        logger.warning("cnu_menu_tool | HTTP 오류 %d", response.status_code)
        return MenuResult(
            date_str=date_str, meals={},
            note=f"식단 페이지 오류 (HTTP {response.status_code})",
        ).to_text()

    soup = BeautifulSoup(response.text, "html.parser")
    table = soup.find("table", class_="menu-tbl")
    if not table:
        logger.warning("cnu_menu_tool | menu-tbl 테이블을 찾을 수 없음")
        return MenuResult(date_str=date_str, meals={}, note="식단 테이블을 찾을 수 없습니다.").to_text()

    thead = table.find("thead")
    cafeteria_names = [th.get_text(strip=True) for th in thead.find_all("th")[1:]]
    available_cafeterias = cafeteria_names[1:]
    logger.debug("cnu_menu_tool | 식당 목록=%s", available_cafeterias)

    tbody = table.find("tbody")
    meals: dict[str, dict[str, list[str]]] = {}
    current_meal: str | None = None

    for row in tbody.find_all("tr"):
        tds = row.find_all("td")
        if not tds:
            continue
        if "building" in tds[0].get("class", []):
            current_meal = tds[0].get_text(strip=True)
            meals.setdefault(current_meal, {})
            person_type = tds[1].get_text(strip=True) if len(tds) > 1 else ""
            menu_start = 2
        else:
            person_type = tds[0].get_text(strip=True)
            menu_start = 1

        if person_type != "학생" or current_meal is None:
            continue

        for idx, td in enumerate(tds[menu_start:]):
            if idx >= len(available_cafeterias):
                break
            p = td.find("p")
            if p:
                items = [ln.strip() for ln in p.get_text("\n").split("\n") if ln.strip()]
            else:
                text = td.get_text(strip=True)
                items = [] if "운영안함" in text else ([text] if text else [])
            meals[current_meal][available_cafeterias[idx]] = items

    # 생활관 식단 병합
    dorm = _fetch_dorm_menu(date_str)
    for meal_key, cafes in dorm.items():
        meals.setdefault(meal_key, {}).update(cafes)

    _VALID_MEAL_TYPES = {"조식", "중식", "석식"}
    if meal_type and meal_type in _VALID_MEAL_TYPES:
        meals = {k: v for k, v in meals.items() if k == meal_type}

    logger.debug("cnu_menu_tool | 파싱 완료  meal_types=%s", list(meals.keys()))
    try:
        _dt = _datetime.strptime(date_str, "%Y.%m.%d").date()
    except ValueError:
        _dt = _date.today()
    return MenuResult(date_str=date_str, meals=meals).to_text() + _build_student_union_1_text(_dt)


@tool
def lookup_cnu_url(keyword: str) -> str:
    """충남대학교 학과·부서·게시판의 URL을 검색합니다. args: keyword='학과명'
    keyword로 이름을 검색해 매칭되는 URL 목록을 반환합니다.
    예: '컴퓨터인공지능학부', '경영학부_notice', '인문대_공지사항'"""
    kw = keyword.lower().replace(" ", "").replace("_", "")
    logger.debug("lookup_cnu_url | IN  keyword=%r  normalized=%r", keyword, kw)
    matches = []
    for entry in _URLS:
        name_norm = entry["name"].lower().replace(" ", "").replace("_", "")
        if kw in name_norm or name_norm in kw:
            matches.append(f"{entry['name']}: {entry['url']}")
    logger.debug("lookup_cnu_url | matches=%d  results=%s", len(matches), matches[:5])
    if not matches:
        return f"'{keyword}'에 해당하는 URL을 찾지 못했습니다. 다른 키워드로 검색하세요."
    result = "\n".join(matches)
    return result + "\n→ 위 URL 중 하나를 fetch_cnu_page(url=...) 로 조회하세요."


@tool
def fetch_cnu_page(url: str) -> str:
    """충남대학교 홈페이지 URL의 내용을 가져옵니다.
    lookup_cnu_url로 찾은 URL에 접근해 공지사항·게시판 내용을 반환합니다.
    url: 가져올 페이지 URL"""
    logger.debug("fetch_cnu_page | IN  url=%r", url)
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; CNU-chatbot/1.0)"},
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.warning("fetch_cnu_page | 요청 실패: %s", exc)
        return f"페이지 로드 실패: {exc}"

    logger.debug("fetch_cnu_page | HTTP %d  content-length=%d", resp.status_code, len(resp.content))
    if resp.status_code >= 400:
        logger.warning("fetch_cnu_page | HTTP 오류 %d  url=%r", resp.status_code, url)
        return f"페이지 로드 실패: HTTP {resp.status_code}"

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()

    main = (
        soup.find("main")
        or soup.find(id="content")
        or soup.find(attrs={"class": lambda c: c and "content" in " ".join(c)})
        or soup.body
    )
    text = (main or soup).get_text(separator="\n", strip=True)
    lines = [ln for ln in text.split("\n") if ln.strip()]
    result = "\n".join(lines)
    logger.debug("fetch_cnu_page | 추출 lines=%d  chars=%d  preview=%r", len(lines), len(result), result[:100])
    return result


# ── 정적 데이터 상수 ──────────────────────────────────────────────

_ACADEMIC_CALENDAR_2026 = """\
[2026학년도 충남대학교 학사일정]

■ 2025년 12월 ~ 2026년 1월
- 12.22(월)~01.13(화): 동기 계절학기
- 01.01(목): 신정
- 01.13(화): 제2학기 성적발표
- 01.20(화): 동기 계절학기 성적발표
- 01.21(수)~02.10(화): 2025학년도 특별학기
- 01.26(월)~01.28(수): 2026학년도 제1학기 예비수강신청
- 01.29(목)~02.04(수): 학사학위취득 유예 신청

■ 2월
- 02.02(월)~02.27(금): 휴학 및 복학 신청
- 02.02(월)~02.06(금): 제1학기 수강신청
- 02.17(화): 설날
- 02.24(화)~02.27(금): 등록금 납부
- 02.25(수): 전기 학위수여식
- 02.27(금): 입학식

■ 3월
- 03.01(일): 3·1절
- 03.02(월): 대체공휴일
- 03.03(화): 제1학기 개강
- 03.03~03.09: 수강신청 확인 및 변경
- 03.03~03.31: 교육과정 적용연도 및 소속 변경 신청
- 03.16(월): 폐강과목 결정
- 03.16~03.20: 융복합창의전공 신청
- 03.23~03.26: 수강신청 취소
- 03.27(금): 수업일수 1/4선
- 03.30~04.03: 2025학년도 후기 조기졸업 신청

■ 4월
- 04.06(월): 수업일수 1/3선
- 04.23(목): 수업일수 1/2선
- 04.28(화)~05.02(금): 제1학기 중간고사

■ 5월
- 05.01(금): 노동절
- 05.05(화): 어린이날
- 05.07~05.11: 하기 계절학기 수강신청
- 05.13(수): 수업일수 2/3선
- 05.22(금): 수업일수 3/4선
- 05.24(일): 부처님오신날
- 05.25(월): 개교기념일

■ 6월
- 06.03(수): 지방선거일
- 06.06(토): 현충일
- 06.09~06.12: 정기휴업일 수업결손 보충강의
- 06.15(월)~06.20(금): 제1학기 기말고사
- 06.22(월): 하기방학 시작 / 하기 계절학기 시작
- 06.22(월)~07.10(금): 하기 계절학기

■ 7월
- 07.10(금): 제1학기 성적발표
- 07.20(월): 하기 계절학기 성적발표
- 07.27~07.29: 제2학기 예비수강신청

■ 8월
- 08.03~08.07: 제2학기 수강신청
- 08.03~08.31: 휴학 및 복학 신청
- 08.15(토): 광복절
- 08.17(월): 대체공휴일
- 08.25(화): 후기 학위수여식
- 08.25~08.28: 등록금 납부

■ 9월
- 09.01(화): 제2학기 개강
- 09.01~09.07: 수강신청 확인 및 변경
- 09.01~09.30: 교육과정 적용연도 및 소속 변경 신청
- 09.14(월): 폐강교과목 결정
- 09.14~09.18: 융복합창의전공 신청
- 09.21~09.28: 수강신청 취소
- 09.25(금): 추석
- 09.29(화): 수업일수 1/4선
- 09.30~10.07: 2026학년도 전기 조기졸업 신청

■ 10월
- 10.03(토): 개천절
- 10.05(월): 대체공휴일
- 10.08(목): 수업일수 1/3선
- 10.09(금): 한글날
- 10.28(수): 수업일수 1/2선
- 10.27(화)~10.31(토): 제2학기 중간고사

■ 11월
- 11.05~11.10: 동기 계절학기 수강신청
- 11.13(금): 수업일수 2/3선
- 11.24(화): 수업일수 3/4선

■ 12월
- 12.08~12.11: 정기휴업일 수업결손 보충강의
- 12.13(일)~12.19(금): 제2학기 기말고사
- 12.21(월): 동기방학 시작 / 동기 계절학기 시작
- 12.21(월)~01.12(화): 동기 계절학기
- 12.25(금): 기독탄신일
"""

_SHUTTLE_BUS_INFO = """\
[충남대학교 셔틀버스 운행 정보 (2026학년도)]

■ 운영기간
- 2026.03.03(화) ~ 2026.12.18(금), 평일(월~금)만 운행
- 공휴일, 지방선거일, 개교기념일, 방학, 수능일 등 휴무

■ 운행노선

1. 교내 순환버스 (대덕캠퍼스 내부)
- 운행시간: 08:30 ~ 17:30 (1시간 간격, 하루 10회)
- 정원: 41명
- 주요 정류장 (순환 순서):
  국제문화회관 → 사회과학대학 → 서문 → 음악대학 →
  동물실험연구소 → 체육관 → 예술대학 → 도서관 →
  생활관(기숙사) → 농과대학 → 동주차장 → (역방향 반복)

2. 보운캠퍼스 연결버스 (대덕 ↔ 보운)
- 대덕 출발: 08:10
- 보운 출발(귀환): 08:50
- 하루 1회 왕복 운행

■ 기타
- 버스 2대 운행
- 교통 상황에 따라 ±5분 조정 가능
- 문의: 행정실 (☏5115)
"""


@tool
def academic_calendar_tool(year: int | str = "2026") -> str:
    """충남대학교 학사일정 데이터베이스에서 연도별 학사일정을 조회합니다.
    year: 조회할 연도 (예: '2026', '2025', 또는 정수 2026)
    수강신청 기간, 개강일, 방학, 학위수여식 등 연간 주요 일정 반환."""
    _ = str(year)
    return _ACADEMIC_CALENDAR_2026


@tool
def shuttle_bus_tool() -> str:
    """충남대학교 셔틀버스 운행 정보를 반환합니다.
    운영기간, 운행시간표, 노선, 주요 정류장 정보 포함."""
    return _SHUTTLE_BUS_INFO


_NOTICE_BASE = (
    "https://plus.cnu.ac.kr/_prog/_board/"
    "?code=sub07_0701&site_dvs_cd=kr&menu_dvs_cd=0701"
)


@tool
def cnu_notice_tool(query: str = "") -> str:
    """충남대학교 학교 전체 공지사항 게시판을 검색합니다.
    query: 검색어 (빈 문자열이면 최신 공지 3개 반환)
    학교 전체 행정·학사 공지에 사용. 학과·단과대 공지는 lookup_cnu_url + fetch_cnu_page 사용."""
    search_url = _NOTICE_BASE + (f"&srch_text={requests.utils.quote(query)}" if query else "")
    logger.debug("cnu_notice_tool | IN  query=%r  url=%s", query, search_url)

    try:
        resp = requests.get(
            search_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; CNU-chatbot/1.0)"},
            timeout=10,
        )
    except requests.RequestException as exc:
        logger.warning("cnu_notice_tool | 요청 실패: %s", exc)
        return f"공지사항 조회 실패: {exc}"

    if resp.status_code >= 400:
        logger.warning("cnu_notice_tool | HTTP %d", resp.status_code)
        return f"공지사항 조회 실패: HTTP {resp.status_code}"

    resp.encoding = "utf-8"
    soup = BeautifulSoup(resp.text, "html.parser")
    rows = soup.select("table tr")

    notices: list[dict] = []
    for row in rows:
        a_tag = row.find("a", href=True)
        if not a_tag:
            continue
        title = a_tag.get_text(strip=True)
        href = a_tag["href"]
        if not href or not title or len(title) < 4:
            continue
        tds = row.find_all("td")
        date = tds[-3].get_text(strip=True) if len(tds) >= 3 else ""
        detail_url = urljoin(search_url, href)
        notices.append({"title": title, "date": date, "url": detail_url})
        if len(notices) >= 3:
            break

    if not notices:
        logger.debug("cnu_notice_tool | 공지 없음")
        return f"'{query}' 관련 공지사항을 찾지 못했습니다." if query else "최신 공지사항을 찾지 못했습니다."

    results: list[str] = []
    for n in notices:
        try:
            detail = requests.get(
                n["url"],
                headers={"User-Agent": "Mozilla/5.0 (compatible; CNU-chatbot/1.0)"},
                timeout=10,
            )
            detail.encoding = "utf-8"
            detail_soup = BeautifulSoup(detail.text, "html.parser")
            for tag in detail_soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            main = (
                detail_soup.find("main")
                or detail_soup.find(id="content")
                or detail_soup.body
            )
            body = (main or detail_soup).get_text(separator="\n", strip=True)
            body_lines = [ln for ln in body.split("\n") if ln.strip()]
            body_text = "\n".join(body_lines)
        except Exception:
            body_text = "(내용 조회 실패)"
        results.append(f"[{n['date']}] {n['title']}\n{body_text}")

    logger.debug("cnu_notice_tool | OUT  %d개 공지 반환", len(results))
    return "\n\n---\n\n".join(results)
