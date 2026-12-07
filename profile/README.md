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
| Docs | [docs](https://github.com/njanagaraj-ai-platform/docs) | Architecture, security model, user guides |
| Infrastructure | [infra-terraform](https://github.com/njanagaraj-ai-platform/infra-terraform) | VMs, private network, firewall, DNS |
| Infrastructure | [infra-ansible](https://github.com/njanagaraj-ai-platform/infra-ansible) | Host hardening, Tailscale, kubeadm cluster |
| Platform | [platform-shared-services](https://github.com/njanagaraj-ai-platform/platform-shared-services) | Keycloak SSO and monitoring stack |
| Platform | [platform-gitops](https://github.com/njanagaraj-ai-platform/platform-gitops) | ArgoCD apps, Helm values, security policies |
| ML | [ml-gpu-api](https://github.com/njanagaraj-ai-platform/ml-gpu-api) | GPU training service secured with Keycloak tokens |
| ML | [ml-pipeline](https://github.com/njanagaraj-ai-platform/ml-pipeline) | PyTorch training code and Airflow pipeline |

## Stack

Terraform · Ansible · Kubernetes (kubeadm) · ArgoCD · Helm · Keycloak · JupyterHub · MLflow · Airflow · PyTorch · FastAPI · Prometheus · Grafana · Loki · Tailscale · GitHub Actions

## Security by design

- Only HTTPS (443) is public. SSH, the Kubernetes API and admin consoles are reachable over Tailscale only.
- Single sign-on through Keycloak, with least-privilege roles for every app.
- No secrets in Git: encrypted with SOPS, scanned with gitleaks and GitHub push protection.
- Restricted pod security, default-deny network policies and image scanning with Trivy.
- GitOps pull model: CI never holds cluster credentials.
- EU-hosted infrastructure and synthetic or public data only.
