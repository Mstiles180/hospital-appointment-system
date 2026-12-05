# Hospital Appointment System

A Flask-based appointment application packaged for local Kubernetes deployment with Minikube.

## Public project artifacts

- Source repository: https://github.com/Mstiles180/hospital-appointment-system
- Docker Hub image: https://hub.docker.com/r/marcellinh/carepoint-hospital-appointment-system

Pull the published image with:

```bash
docker pull marcellinh/carepoint-hospital-appointment-system:latest
```

## Architecture and operating assumptions

- Flask is served by Gunicorn inside a non-root container.
- Kubernetes runs one replica and mounts a 1 GiB persistent volume for SQLite data.
- The single replica is intentional: SQLite and Minikube's local `ReadWriteOnce` volume are not a horizontally scalable, zero-downtime design.
- The application signing key is generated locally by the deployment script and stored in a Kubernetes Secret. It is not committed to this repository.
- Doctors can view only patient records linked to their appointments; receptionist and administrator roles manage the full patient list.
- Doctors can mark their own scheduled appointments as done; this removes the appointment from the schedule.
- The pod uses resource limits, a read-only root filesystem, dropped Linux capabilities, health probes, and no service-account token.
- The Docker build excludes local environment files, databases, backups, virtual environments, and screenshots via `.dockerignore`.

## Prerequisites

- Docker
- Minikube with a running profile
- `kubectl` configured to use the `minikube` context
- Python 3 for generating an application secret

## Local checks

Run the focused application tests:

```bash
venv/bin/python -m unittest discover -s tests -v
```

Check the source compiles:

```bash
venv/bin/python -m py_compile app/app.py app/wsgi.py
```

## Docker Compose volume permissions

The application runs as UID/GID `10001`. If a named data volume was created by
an older image and booking fails, check `docker compose logs hospital-app` for
`attempt to write a readonly database`. When that specific error is present,
repair ownership without deleting the database or appointments:

```bash
docker compose exec --user 0 hospital-app chown -R 10001:10001 /app/data
docker compose restart hospital-app
curl http://localhost:5000/health
```

## Run and verify with Docker Compose

```bash
docker compose up --build --detach
docker compose ps
curl http://localhost:5000/health
```

## Deploy and verify on Minikube

From the project directory:

```bash
bash scripts/deploy-minikube.sh
bash scripts/verify-minikube.sh
kubectl get pods,services,pvc --namespace hospital-system
kubectl logs deployment/hospital-appointment --namespace hospital-system
```

Open the application with:

```bash
minikube service hospital-appointment --namespace hospital-system
```

The health endpoint is available at `/health`. To create the initial administrator account, use a local port-forward and run the Flask CLI inside the pod:

```bash
kubectl exec -it deployment/hospital-appointment --namespace hospital-system -- \
  flask --app app create-user
```

The interactive account creation command prompts for a username, full name, role, and password. Do not put credentials in the repository or screenshots.

## Evidence for the assessment report

Capture genuine terminal output and screenshots after running the checks above. Include the current shell user and hostname (`id -un` and `hostname`), `git log --oneline --graph --all`, `kubectl get pods,services,pvc`, and the health-check response. The assessment PDF and supporting ZIP are separate submission artifacts and are excluded from the public source repository. Use genuine, redacted screenshots and do not include credentials, `.env`, or patient records.
