# AI Platform Lab

AI Platform Lab is a small AI platform built as code. It trains an image model, tracks every training run, and serves
the model through an API that only signed-in clients can call.

It runs on one laptop today. An Ansible playbook sets up a Lima VM, and the same playbook will set up a cloud server
later. The first version works end to end: train a model, track it in MLflow, and get predictions from the API with a
Keycloak token. Prometheus, Grafana and a Kubernetes deployment on kind come next.

The [handbook](https://njanagaraj-ai-platform.github.io/handbook/) shows the design and how to use the platform.

## Repositories

| Repository | What it holds |
|---|---|
| [infra](https://github.com/njanagaraj-ai-platform/infra) | The Ansible playbook and Lima VM, with nginx, Keycloak, Postgres and MLflow. Prometheus and Grafana come next |
| [training](https://github.com/njanagaraj-ai-platform/training) | PyTorch training code, tracked in MLflow |
| [model-service](https://github.com/njanagaraj-ai-platform/model-service) | A FastAPI service that serves the model, secured with Keycloak tokens. A kind deployment comes next |
| [handbook](https://github.com/njanagaraj-ai-platform/handbook) | The source of the handbook: architecture, user guide, data protection and next steps |

## Built with

Lima, Ansible, Docker Compose, nginx, Keycloak, Postgres, MLflow, PyTorch, FastAPI and GitHub Actions. Prometheus,
Grafana and kind come next.

## Security rules

These rules apply to every part of the platform:

- nginx is the only way in, and it serves HTTPS only.
- The model API accepts only requests that carry a valid Keycloak token.
- Secrets go in Git only when Ansible Vault has encrypted them. gitleaks and GitHub push protection check for plain ones.
- Containers run as a normal user, not root.
- Container images and GitHub Actions are pinned to exact versions.
- The platform uses only public or synthetic data.
