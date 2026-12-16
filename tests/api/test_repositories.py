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
    workspace_root,
):
    repository_path = workspace_root / "registration-test"
    repository_path.mkdir()

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(repository_path)},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == repository_path.name
    assert data["root_path"] == str(repository_path.resolve())
    assert data["id"] is not None


def test_list_repositories_returns_only_current_users(
    client,
    db_session: Session,
    test_user: User,
    second_user: User,
    workspace_root,
):
    first_path = workspace_root / "first"
    second_path = workspace_root / "second"

    first_path.mkdir()
    second_path.mkdir()

    first_repository = create_repository(
        db_session,
        test_user,
        str(first_path.resolve()),
    )

    create_repository(
        db_session,
        second_user,
        str(second_path.resolve()),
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
    workspace_root,
):
    repository_path = workspace_root / "duplicate-test"
    repository_path.mkdir()

    headers = {"X-Test-User-ID": str(test_user.id)}
    payload = {"root_path": str(repository_path)}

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
    workspace_root,
):
    missing_path = workspace_root / "does-not-exist"

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(missing_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Repository path does not exist."


def test_registration_rejects_file_as_repository_path(
    client,
    test_user: User,
    workspace_root,
):
    file_path = workspace_root / "example.py"
    file_path.write_text("print('hello')")

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(file_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Repository path must be a directory."


def test_registration_rejects_repository_outside_workspace(
    client,
    test_user: User,
    tmp_path,
    workspace_root,
):
    outside_path = tmp_path / "outside-repository"
    outside_path.mkdir()

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(outside_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Repository must be located inside the configured workspace."
    )


def test_registration_rejects_path_traversal(
    client,
    test_user: User,
    workspace_root,
):
    outside_path = workspace_root.parent / "outside-repository"
    outside_path.mkdir()

    traversal_path = workspace_root / ".." / "outside-repository"

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(traversal_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Repository must be located inside the configured workspace."
    )


def test_registration_rejects_symlink_pointing_outside_workspace(
    client,
    test_user: User,
    tmp_path,
    workspace_root,
):
    outside_path = tmp_path / "outside-symlink-target"
    outside_path.mkdir()

    symlink_path = workspace_root / "external-link"
    symlink_path.symlink_to(outside_path, target_is_directory=True)

    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(symlink_path)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Repository must be located inside the configured workspace."
    )


def test_registration_rejects_workspace_root_itself(
    client,
    test_user: User,
    workspace_root,
):
    response = client.post(
        "/repositories",
        headers={"X-Test-User-ID": str(test_user.id)},
        json={"root_path": str(workspace_root)},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "The workspace root itself cannot be registered."
    )
