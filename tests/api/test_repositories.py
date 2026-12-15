from sqlalchemy.orm import Session

from gitsherlock.storage.orm import Repository, User


def create_repository(
    session: Session,
    user: User,
    root_path: str,
) -> Repository:
    repository = Repository(
        user_id=user.id,
        name="Test Repository",
        root_path=root_path,
    )

    session.add(repository)
    session.commit()
    session.refresh(repository)

    return repository


def test_user_can_register_own_repository(
    client,
    test_user: User,
    tmp_path,
):
    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(tmp_path)},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == tmp_path.name
    assert data["root_path"] == str(tmp_path.resolve())
    assert data["id"] is not None


def test_list_repositories_returns_only_current_users(
    client,
    db_session: Session,
    test_user: User,
    second_user: User,
    tmp_path,
):
    first_repository = create_repository(
        db_session,
        test_user,
        str(tmp_path / "first"),
    )

    create_repository(
        db_session,
        second_user,
        str(tmp_path / "second"),
    )

    response = client.get(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == first_repository.id
    assert data[0]["name"] == first_repository.name


def test_user_cannot_register_same_repository_twice(
    client,
    test_user: User,
    tmp_path,
):
    headers = {"X-Test-User-ID": str(test_user.id)}
    payload = {"root_path": str(tmp_path)}

    first_response = client.post(
        "/repositories",
        headers=headers,
        json=payload,
    )

    second_response = client.post(
        "/repositories",
        headers=headers,
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409
    assert second_response.json()["detail"] == ("Repository is already registered.")


def test_registration_rejects_nonexistent_repository_path(
    client,
    test_user: User,
    tmp_path,
):
    missing_path = tmp_path / "does-not-exist"

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(missing_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Repository path does not exist."
    assert str(tmp_path) not in response.text


def test_registration_rejects_file_as_repository_path(
    client,
    test_user: User,
    tmp_path,
):
    file_path = tmp_path / "example.py"
    file_path.write_text("print('hello')")

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(file_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Repository path must be a directory."
    assert str(tmp_path) not in response.text
