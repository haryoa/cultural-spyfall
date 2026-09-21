"""Exercise real routes, role visibility, turn permissions, and event delivery."""

import uuid

import pytest
from fastapi.testclient import TestClient
from src.api.game_manager import game_manager
from src.api.main import app


@pytest.fixture
def game():
    with TestClient(app) as client:
        game_id = "test-" + uuid.uuid4().hex[:10]
        response = client.post(
            "/games",
            json={
                "game_id": game_id,
                "creator_player_id": "p1",
                "creator_name": "Alice",
            },
        )
        assert response.status_code == 200, response.text
        for pid, name in [("p2", "Bob"), ("p3", "Chen")]:
            response = client.post(
                f"/games/{game_id}/players",
                json={"player_id": pid, "name": name, "user_type": "discord_user"},
            )
            assert response.status_code == 200, response.text
        yield client, game_id
        assert client.delete(f"/games/{game_id}").status_code == 200


def post_ok(client, path, body=None):
    response = client.post(path, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_controlled_game_question_answer_and_surrender(game):
    client, game_id = game
    base = f"/games/{game_id}"
    post_ok(
        client,
        base + "/assign-spy",
        {"admin_key": "local-test-key", "new_spy_id": "p3"},
    )
    post_ok(
        client,
        base + "/assign-location",
        {"admin_key": "local-test-key", "location": "Beach"},
    )
    post_ok(client, base + "/start")
    state = client.get(base + "/state").json()
    assert state["spy_id"] == "p3"
    assert state["location"] == "Beach"
    assert state["phase"] == "round_robin_question"
    spy_info = client.get(base + "/player/p3/info").json()
    assert spy_info["is_spy"] is True and "location" not in spy_info
    assert client.get(base + "/player/p1/info").json()["location"] == "Beach"

    state_manager = game_manager.get_game(game_id)
    permissions = state_manager.get_permissions_info()["allowed_actions"]
    questioner = permissions["ask_question"][0]
    answerer = permissions["answer_question"]
    with client.websocket_connect(f"/ws/games/{game_id}") as socket:
        post_ok(
            client,
            base + "/questions",
            {
                "questioner_id": questioner,
                "target_id": answerer,
                "question": "Would you spend time outdoors here?",
            },
        )

        for _ in range(5):
            event = socket.receive_json()
            if event["type"] == "question_asked":
                break
        else:
            pytest.fail("Question event was not delivered")
    assert client.get(base + "/state").json()["phase"] == "round_robin_answer"
    post_ok(
        client, base + "/answers", {"answerer_id": answerer, "answer": "Usually, yes."}
    )

    post_ok(client, base + "/surrender", {"player_id": "p3"})
    assert client.get(base + "/state").json()["phase"] == "end_game"
    assert client.get(base + "/recap").status_code == 200


def test_invalid_admin_key_rejected(game):
    client, game_id = game
    response = client.post(
        f"/games/{game_id}/assign-spy",
        json={"admin_key": "wrong-key", "new_spy_id": "p3"},
    )
    assert response.status_code == 403


def test_wrong_player_cannot_ask(game):
    client, game_id = game
    post_ok(client, f"/games/{game_id}/start")
    permissions = game_manager.get_game(game_id).get_permissions_info()[
        "allowed_actions"
    ]
    allowed = permissions["ask_question"][0]
    wrong = next(pid for pid in ["p1", "p2", "p3"] if pid != allowed)
    response = client.post(
        f"/games/{game_id}/questions",
        json={"questioner_id": wrong, "target_id": allowed, "question": "Out of turn?"},
    )
    assert response.status_code == 400
