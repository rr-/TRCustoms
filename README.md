# TRCustoms

A website dedicated to custom levels for classic Tomb Raider games.

Visit it here: https://trcustoms.org/

![](screenshot.jpg)

## Technology stack

- Docker
- Python3.10
- Django
- Django Rest Framework
- PostgreSQL
- React
- React Hooks

## Working with the project

This project uses Docker. Before continuing, please make sure you have Docker
installed on your machine and its daemon is up and running.

#### Running the development environment

Run the following commands:

```
cp .env.example .env
docker-compose build
docker-compose up
```

Create a super user:

```
docker-compose run --rm trcustoms manage createsuperuser
```

To go to the website, visit `http://localhost:8000/`.
To log in to Django admin, visit `http://localhost:8000/admin/`.

#### Running tests

```
docker-compose run --rm trcustoms tests
```

#### Running Bash shell

```
docker-compose run --rm trcustoms shell
```

#### Running Django shell

```
docker-compose run --rm trcustoms manage shell
```

#### Running the production environment

```
docker-compose -f docker-compose.prod.yml build
docker-compose -f docker-compose.prod.yml up
```

After that, a reverse proxy to localhost:8000 needs to be created in the target
environment. HTTPS certificates need to be handled manually. Currently we are
not using any horizontal scaling.

#### Uploads

Where `USE_AWS_STORAGE` is on, clients upload files straight to the bucket with
a presigned URL rather than posting them through the backend, so a level file
no longer occupies a worker for the length of its transfer. This requires a
CORS policy on the bucket allowing `PUT` from the site's origin, along the
lines of:

```json
[
  {
    "AllowedOrigins": ["https://trcustoms.org"],
    "AllowedMethods": ["PUT"],
    "AllowedHeaders": ["content-type"],
    "MaxAgeSeconds": 3600
  }
]
```

Setting `USE_PRESIGNED_UPLOADS=0` turns this off: clients fall back to posting
files to the backend, which needs no frontend deploy and no bucket changes.

Level archives and files of at least 5 MiB use resumable uploads in 5 MiB
chunks. With bucket storage, these go directly to an S3 multipart upload;
with local storage, chunks are staged in `CACHE_DIR/upload_sessions`.
The uploader retries interrupted chunks and provides Pause and Resume buttons.
After refreshing or reopening the page, select the same unchanged file to
continue from its last completed chunk. Session IDs are saved per account in
browser storage; the browser still requires you to select the file again.

Pending sessions expire after seven days without activity. The existing
unreferenced-file cleanup task removes their staged files and aborts their
bucket multipart uploads. Resumable uploads calculate checksums in Celery
after completion, so the Celery worker must be running.

### Hiding levels

Django admin's level form has an `Is deleted` checkbox. Selecting it hides the
level, downloads, reviews, ratings, walkthroughs and playlist entries from the
site, including moderator-facing APIs. Django admin retains the records;
clearing the checkbox restores them. Attached files are kept during cleanup.

## Development guidelines

This project also uses [pre-commit](https://pre-commit.com/). Before making
your first pull request, make sure you have it installed on your machine and in
the project repository by running the following commands:

```
python3 -m pip install pre-commit
pre-commit install
```

### Theme colors

Run `npm run lint` in `frontend` to lint frontend code and CSS. Color literals
belong in `frontend/src/themes.css`; component styles must use theme variables.
The CSS rule also checks custom properties and variable fallbacks. Relative
color adjustments and mixes based on theme variables are allowed, as are
`transparent` and `currentColor`.

### Commit messages

Use `module: imperative description`, naming the area changed, for example
`levels: add labels` or `backend+frontend: share validation`. Spell prefixes
as files or folders: lowercase, underscores within names, `/` between folders,
and `+` between modules. Conventional Commit types (`feat:`, `fix(levels):`,
etc.) are rejected. Keep the subject at most 50 characters, without a final
period, and separate a body with a blank line. Wrap body lines at 72 characters
and omit trailers, including `Co-Authored-By` and `Signed-off-by`.

Run `prek install` to install both file and commit message hooks. CI also
validates every new commit on pushes and pull requests, so skipping a local
hook does not skip validation. Run `python3 -m unittest discover -s scripts/tests`
to test the checker, or `python3 scripts/check_commit_msg.py --range BASE..HEAD`
to check a branch.
