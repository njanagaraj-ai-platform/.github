# AI Platform Lab

AI Platform Lab is a small AI platform built as code. It trains an image model, tracks every training run, and serves
the model through an API that only signed-in clients can call.

It runs on one laptop today. An Ansible playbook sets up a Lima VM, and the same playbook will set up a cloud server
later. The first version works end to end: train a model, track it in MLflow, and get predictions from the API with a
Keycloak token. Prometheus collects metrics from nginx and the model service, and Grafana shows them, with sign-in
through Keycloak.

The [handbook](https://njanagaraj-ai-platform.github.io/handbook/) shows the design and how to use the platform.

## Repositories

| Repository | What it holds |
|---|---|
| [infra](https://github.com/njanagaraj-ai-platform/infra) | The Ansible playbook and Lima VM, with nginx, Keycloak, Postgres, MLflow, Prometheus and Grafana. Also these repos' GitHub settings, as OpenTofu code |
| [training](https://github.com/njanagaraj-ai-platform/training) | PyTorch training code, tracked in MLflow |
| [model-service](https://github.com/njanagaraj-ai-platform/model-service) | A FastAPI service that serves the model, secured with Keycloak tokens |
| [handbook](https://github.com/njanagaraj-ai-platform/handbook) | The source of the handbook: architecture, user guide, data protection and next steps |

## Built with

Lima, Ansible, Docker Compose, nginx, Keycloak, Postgres, MLflow, Prometheus, Grafana, OpenTofu, PyTorch, FastAPI and
GitHub Actions.

## Security rules

These rules apply to every part of the platform:

- nginx is the only way in, and it serves HTTPS only.
- The model API accepts only requests that carry a valid Keycloak token.
- People sign in to Grafana only through Keycloak.
- Secrets go in Git only when Ansible Vault has encrypted them. gitleaks and GitHub push protection check for plain ones.
- Containers run as a normal user, not root.
- Container images and GitHub Actions are pinned to exact versions.
- The platform uses only public or synthetic data.
