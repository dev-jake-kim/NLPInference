from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date as _date
from functools import lru_cache
from typing import Any

import requests
from bs4 import BeautifulSoup
from langchain_core.tools import tool

from config import NAVER_CLIENT_ID, NAVER_CLIENT_SECRET
from urls import URLS as _URLS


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
    "공대": Coord(36.3710, 127.3478, ("공대", "공과대학", "공학대학")),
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

_HTML_TAG_RE = __import__("re").compile(r"<[^>]+>")
_html_unescape = __import__("html").unescape


def _strip_html(text: str) -> str:
    return _html_unescape(_HTML_TAG_RE.sub("", text)).strip()


@lru_cache(maxsize=128)
def _geocode_naver(name: str) -> tuple[str, Coord] | None:
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        return None
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET,
    }
    for prefix in ("충남대 ", "충남대학교 "):
        try:
            resp = requests.get(
                "https://openapi.naver.com/v1/search/local.json",
                headers=headers,
                params={"query": f"{prefix}{name}", "display": 1},
                timeout=5,
            )
        except requests.RequestException:
            return None
        if resp.status_code >= 400:
            return None
        items = resp.json().get("items", [])
        if items:
            item = items[0]
            mapx, mapy = item.get("mapx"), item.get("mapy")
            if mapx and mapy:
                lon = int(mapx) / 1e7  # Naver Local Search returns WGS84 × 10^7
                lat = int(mapy) / 1e7
                return name, Coord(lat=lat, lon=lon, aliases=())
    return None


def resolve_location(name: str) -> tuple[str, Coord] | None:
    name_stripped = name.strip().lower()
    for key in CAMPUS_COORDS:
        if key.lower() == name_stripped:
            return key, CAMPUS_COORDS[key]
    canonical = _ALIAS_MAP.get(name_stripped)
    if canonical:
        return canonical, CAMPUS_COORDS[canonical]
    return _geocode_naver(name.strip())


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
        for i, p in enumerate(self.places[:5], 1):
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
        for i, item in enumerate(self.items[:5], 1):
            title = _strip_html(item.get("title", ""))
            description = _strip_html(item.get("description", ""))
            link = item.get("originallink") or item.get("link", "")
            pub_date = item.get("pubDate", "")
            date_str = f" ({pub_date})" if pub_date else ""
            lines.append(f"{i}. {title}{date_str}")
            if description:
                lines.append(f"   {description[:120]}")
            if link:
                lines.append(f"   {link}")
        lines.append(f"(출처: Naver, {self.note})")
        return "\n".join(lines)


@dataclass
class MenuResult:
    date_str: str
    meals: dict[str, dict[str, list[str]]]
    note: str = ""

    def to_text(self) -> str:
        if not self.meals:
            return f"{self.date_str} 식단 정보를 찾을 수 없습니다. ({self.note})"
        lines = [f"[충남대학교 식단 — {self.date_str}]"]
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
    """충남대 캠퍼스 내 두 위치 사이의 도보 이동 시간을 계산합니다.
    origin: 출발지 건물·장소명 (예: 정문, 중앙도서관, 제1학생회관, 공대)
    destination: 목적지 건물·장소명
    하드코딩되지 않은 장소는 Naver 지도 API로 자동 조회합니다."""
    origin_resolved = resolve_location(origin)
    if origin_resolved is None:
        return RouteResult(
            origin=origin, destination=destination,
            distance_meters=0, walking_minutes=-1,
            note=f"'{origin}'을(를) 캠퍼스 위치 목록 및 외부 검색에서 찾을 수 없습니다.",
        ).to_text()

    destination_resolved = resolve_location(destination)
    if destination_resolved is None:
        return RouteResult(
            origin=origin, destination=destination,
            distance_meters=0, walking_minutes=-1,
            note=f"'{destination}'을(를) 캠퍼스 위치 목록 및 외부 검색에서 찾을 수 없습니다.",
        ).to_text()

    origin_name, origin_coord = origin_resolved
    dest_name, dest_coord = destination_resolved
    distance = _haversine_meters(origin_coord, dest_coord)
    walking_minutes = (distance * 1.3) / WALKING_SPEED_MPS / 60

    return RouteResult(
        origin=origin_name, destination=dest_name,
        distance_meters=round(distance),
        walking_minutes=round(walking_minutes, 1),
        note="직선거리 기준 예상값이며 실제 경로에 따라 다를 수 있습니다.",
    ).to_text()


@tool
def nearby_places_tool(query: str, location: str = "충남대학교 정문") -> str:
    """충남대학교 주변의 장소를 Naver 로컬 검색으로 조회합니다.
    query: 검색어 (예: 맛집, 카페, 편의점, 약국)
    location: 검색 중심 위치 (기본값: 충남대학교 정문)"""
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        return PlacesResult(
            query=query, location=location, places=[], source="stub",
            note="NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수가 필요합니다.",
        ).to_text()

    try:
        response = requests.get(
            "https://openapi.naver.com/v1/search/local.json",
            headers={
                "X-Naver-Client-Id": NAVER_CLIENT_ID,
                "X-Naver-Client-Secret": NAVER_CLIENT_SECRET,
            },
            params={"query": f"{location} {query}".strip(), "display": 5, "sort": "random"},
            timeout=10,
        )
    except requests.RequestException as exc:
        return PlacesResult(
            query=query, location=location, places=[], source="naver",
            note=f"Naver API 요청 실패: {exc}",
        ).to_text()

    if response.status_code >= 400:
        return PlacesResult(
            query=query, location=location, places=[], source="naver",
            note=f"Naver API 오류 (HTTP {response.status_code})",
        ).to_text()

    return PlacesResult(
        query=query, location=location,
        places=response.json().get("items", []),
        source="naver",
        note="조회 시점 기준이며 영업 여부는 방문 전 확인하세요.",
    ).to_text()


@tool
def web_search_tool(query: str, search_type: str = "web") -> str:
    """Naver 검색으로 최신 뉴스나 웹 문서를 조회합니다.
    query: 검색어
    search_type: 'news'(최신 뉴스) 또는 'web'(웹 문서, 기본값)
    날씨·행사·최신 공지처럼 RAG에 없는 실시간 정보에 사용하세요."""
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        return WebSearchResult(
            query=query, search_type=search_type, items=[], source="stub",
            note="NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수가 필요합니다.",
        ).to_text()

    endpoint = (
        "https://openapi.naver.com/v1/search/news.json"
        if search_type == "news"
        else "https://openapi.naver.com/v1/search/webkr.json"
    )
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
        return WebSearchResult(
            query=query, search_type=search_type, items=[], source="naver",
            note=f"Naver API 요청 실패: {exc}",
        ).to_text()

    if response.status_code >= 400:
        return WebSearchResult(
            query=query, search_type=search_type, items=[], source="naver",
            note=f"Naver API 오류 (HTTP {response.status_code})",
        ).to_text()

    return WebSearchResult(
        query=query, search_type=search_type,
        items=response.json().get("items", []),
        source="naver",
        note="조회 시점 기준이며 내용은 변경될 수 있습니다.",
    ).to_text()


@tool
def cnu_menu_tool(date_str: str = "", meal_type: str = "") -> str:
    """충남대학교 교내 식당의 오늘 또는 특정 날짜 식단을 조회합니다.
    date_str: 조회할 날짜 (YYYY.MM.DD 형식, 빈 문자열이면 오늘)
    meal_type: 조식/중식/석식 중 하나 (빈 문자열이면 전체)"""
    if not date_str:
        date_str = _date.today().strftime("%Y.%m.%d")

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
        return MenuResult(date_str=date_str, meals={}, note=f"식단 조회 실패: {exc}").to_text()

    if response.status_code >= 400:
        return MenuResult(
            date_str=date_str, meals={},
            note=f"식단 페이지 오류 (HTTP {response.status_code})",
        ).to_text()

    soup = BeautifulSoup(response.text, "html.parser")
    table = soup.find("table", class_="menu-tbl")
    if not table:
        return MenuResult(date_str=date_str, meals={}, note="식단 테이블을 찾을 수 없습니다.").to_text()

    thead = table.find("thead")
    cafeteria_names = [th.get_text(strip=True) for th in thead.find_all("th")[1:]]
    available_cafeterias = cafeteria_names[1:]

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

    if meal_type:
        meals = {k: v for k, v in meals.items() if k == meal_type}

    return MenuResult(date_str=date_str, meals=meals).to_text()


@tool
def lookup_cnu_url(keyword: str) -> str:
    """충남대학교 학과·부서·게시판의 URL을 검색합니다.
    keyword로 이름을 검색해 매칭되는 URL 목록을 반환합니다.
    예: '컴퓨터인공지능학부', '경영학부_notice', '인문대_공지사항'"""
    kw = keyword.lower().replace(" ", "").replace("_", "")
    matches = []
    for entry in _URLS:
        name_norm = entry["name"].lower().replace(" ", "").replace("_", "")
        if kw in name_norm or name_norm in kw:
            matches.append(f"{entry['name']}: {entry['url']}")
    if not matches:
        return f"'{keyword}'에 해당하는 URL을 찾지 못했습니다. 다른 키워드로 검색하세요."
    return "\n".join(matches[:15])


@tool
def fetch_cnu_page(url: str) -> str:
    """충남대학교 홈페이지 URL의 내용을 가져옵니다.
    lookup_cnu_url로 찾은 URL에 접근해 공지사항·게시판 내용을 반환합니다.
    url: 가져올 페이지 URL"""
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; CNU-chatbot/1.0)"},
            timeout=10,
        )
    except requests.RequestException as exc:
        return f"페이지 로드 실패: {exc}"

    if resp.status_code >= 400:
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
    lines = [ln for ln in text.split("\n") if ln.strip()][:60]
    return "\n".join(lines)[:3000]
