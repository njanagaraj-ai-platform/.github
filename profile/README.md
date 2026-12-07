# AI Platform Lab

A small, secure, modular AI platform built entirely as code. Users sign in once, open a notebook, train a model on GPU, track it and deploy it, on infrastructure that can be rebuilt from scratch.

> **Status:** in active development. Repositories are made public as each component is completed.

## Architecture

```mermaid
flowchart TB
  users["Users"] -->|HTTPS| shared
  users -->|HTTPS| k8s
  subgraph shared["Shared services server"]
    kc["Keycloak SSO"]
    mon["Grafana · Prometheus · Loki"]
  end
  subgraph k8s["Kubernetes cluster (kubeadm, EU cloud)"]
    argo["ArgoCD"]
    jh["JupyterHub"]
    mlf["MLflow"]
    af["Airflow"]
  end
  gpu["GPU training API"]
  af -.->|Tailscale + token| gpu
  jh -->|OIDC| kc
  mlf -->|OIDC| kc
```

Full design: [docs/architecture.md](https://github.com/njanagaraj-ai-platform/docs/blob/main/docs/architecture.md)

## Repositories

| Area | Repository | Purpose |
|---|---|---|
| Planning | [planning](https://github.com/njanagaraj-ai-platform/planning) | Plan, architecture and the issue board |
| Infrastructure | [infra](https://github.com/njanagaraj-ai-platform/infra) | Lima VM, Ansible, nginx, Keycloak, MLflow and monitoring |
| ML | [training](https://github.com/njanagaraj-ai-platform/training) | PyTorch training code, tracked in MLflow |
| ML | [model-service](https://github.com/njanagaraj-ai-platform/model-service) | FastAPI model API secured with Keycloak tokens |
| Docs | [handbook](https://github.com/njanagaraj-ai-platform/handbook) | User guide |

## Stack

Terraform · Ansible · Kubernetes (kubeadm) · ArgoCD · Helm · Keycloak · JupyterHub · MLflow · Airflow · PyTorch · FastAPI · Prometheus · Grafana · Loki · Tailscale · GitHub Actions

## Security by design

- Only HTTPS (443) is public. SSH, the Kubernetes API and admin consoles are reachable over Tailscale only.
- Single sign-on through Keycloak, with least-privilege roles for every app.
- No secrets in Git: encrypted with SOPS, scanned with gitleaks and GitHub push protection.
- Restricted pod security, default-deny network policies and image scanning with Trivy.
- GitOps pull model: CI never holds cluster credentials.
- EU-hosted infrastructure and synthetic or public data only.
