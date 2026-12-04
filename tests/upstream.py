"""A deterministic stand-in for the campus information site."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from room_scout.campus import CampusClient

SEATS = {450: 301, 451: 62, 452: 40, 453: 31, 700: 120, 900: 60}


def course(
    name: str,
    start: int,
    end: int,
    *,
    teacher: str = "张三",
    day: int = 5,
    source: str = "本",
    weeks: str = "1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16",
) -> dict[str, Any]:
    return {
        "courseName": name,
        "startSection": start,
        "endSection": end,
        "startWeek": 1,
        "endWeek": 16,
        "assignedWeeks": weeks,
        "dayinweek": day,
        "sjly": source,
        "teacherName": teacher,
    }


def respond(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/" and request.method == "GET":
        return httpx.Response(200, text="ok", headers={"set-cookie": "JSESSIONID=test; Path=/"})
    if path == "/roomAttr/findRoomDetail":
        room_id = int(request.read().decode().split("=")[-1])
        return httpx.Response(
            200,
            json={
                "code": 200,
                "data": {
                    "build": {"id": room_id, "type": "5", "roomTypeNames": "多媒体教室"},
                    "roomAttrList": [
                        {
                            "name": "座位数",
                            "value": str(SEATS.get(room_id, 0)),
                            "code": "INFO-JS-ZWS",
                        }
                    ],
                },
            },
        )
    if path == "/build/findAreaBuild":
        return httpx.Response(
            200,
            json={
                "code": 200,
                "data": {
                    "buildList": [
                        {
                            "id": 3,
                            "name": "闵行校区",
                            "children": [
                                {"id": 126, "name": "上院"},
                                {"id": 128, "name": "中院"},
                            ],
                        },
                        {
                            "id": 662,
                            "name": "徐汇校区",
                            "children": [{"id": 663, "name": "新上院"}],
                        },
                    ]
                },
            },
        )
    if path == "/course/findCurSemesterExt":
        return httpx.Response(200, json={"code": 200, "data": {"week": 12}})
    if path == "/build/findBuildRoomType":
        body = request.read().decode()
        if "buildId=128" in body:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "data": {
                        "floorList": [
                            {
                                "name": "中院一层",
                                "children": [{"id": 900, "name": "中院100", "roomCode": "ZY100"}],
                            }
                        ]
                    },
                },
            )
        if "buildId=663" in body:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "data": {
                        "floorList": [
                            {
                                "name": "新上院一层",
                                "roomStuNumbs": [{"roomId": 700, "actualStuNum": 2}],
                                "children": [
                                    {
                                        "id": 700,
                                        "name": "新上院100",
                                        "roomCode": "XS100",
                                        "roomCourseList": [course("数据结构", 13, 13)],
                                    }
                                ],
                            }
                        ]
                    },
                },
            )
        return httpx.Response(
            200,
            json={
                "code": 200,
                "data": {
                    "floorList": [
                        {
                            "name": "上院一层",
                            "roomStuNumbs": [
                                {"roomId": 450, "actualStuNum": 20},
                                {"roomId": 451, "actualStuNum": 3},
                                {"roomId": 452, "actualStuNum": 9},
                                {"roomId": 453, "actualStuNum": 6},
                            ],
                            "children": [
                                {
                                    "id": 450,
                                    "name": "上院100",
                                    "roomCode": "SY100",
                                    "freeRoom": "0",
                                    "roomCourseList": [course("高等数学", 9, 10)],
                                },
                                {
                                    "id": 451,
                                    "name": "上院101",
                                    "roomCode": "SY101",
                                    "freeRoom": "0",
                                    "roomCourseList": [course("晚课", 13, 13)],
                                },
                                {
                                    "id": 452,
                                    "name": "上院102",
                                    "roomCode": "SY102",
                                    "freeRoom": "0",
                                    "roomCourseList": [],
                                },
                                {
                                    "id": 453,
                                    "name": "上院103",
                                    "roomCode": "SY103",
                                    "freeRoom": "1",
                                    "roomCourseList": [],
                                },
                            ],
                        }
                    ]
                },
            },
        )
    if path == "/roomCloseState/findRoomAttrValueByCode":
        body = request.read().decode()
        if "buildId=126" in body:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "data": [
                        {
                            "type": "0",
                            "roomName": "上院102",
                            "date": "2026-12-04",
                            "sectionMap": {
                                str(index): (0 if index >= 11 else 1) for index in range(1, 15)
                            },
                        }
                    ],
                },
            )
        return httpx.Response(200, json={"code": 200, "data": []})
    return httpx.Response(404, json={"code": 404, "data": None})


def upstream_client(handler: Callable[[httpx.Request], httpx.Response] = respond) -> CampusClient:
    return CampusClient(
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://ids.sjtu.edu.cn",
        )
    )
