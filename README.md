# Cards payment microservices on OpenShift

A small card payment application for a hands-on OpenShift demo: a web page, two
backend services and a PostgreSQL database, each in its own container.

It fits in the free Red Hat Developer Sandbox. It uses published test card numbers
only, and no real money moves.

![The demo page: a payment travelling from the frontend to the API, authorizer and database](docs/demo-page.png)

## The topology

```mermaid
flowchart LR
  user([Browser]) -->|HTTPS route| fe
  subgraph project["Your OpenShift project"]
    subgraph front[Frontend tier]
      fe["frontend<br/>nginx"]
    end
    subgraph back[Backend tier]
      api["payments-api<br/>Python"]
      auth["authorizer<br/>Python"]
    end
    subgraph data[Database tier]
      db[("database<br/>PostgreSQL")]
      vol[/1 GiB volume/]
    end
    fe --> api
    api -->|approve or decline?| auth
    api -->|store the result| db
    db --- vol
  end
```

| Service | What it does | Folder |
| --- | --- | --- |
| `frontend` | Serves the page and passes `/api` calls on. The only part reachable from the internet. | `services/frontend` |
| `payments-api` | Takes a payment, asks the authorizer, stores the result. | `services/payments-api` |
| `authorizer` | Approves or declines with ISO 8583 style codes, such as 00 and 51. Keeps no data. | `services/authorizer` |
| `database` | PostgreSQL 16 on a persistent volume. | `openshift/app/database.yaml` |

## How the code reaches OpenShift

```mermaid
flowchart LR
  code[Code on GitHub] --> build["OpenShift builds<br/>each Dockerfile"]
  build --> stream["Image stored in the<br/>cluster registry"]
  stream --> roll["New pods start,<br/>old pods stop"]
```

## Run it on OpenShift

You need a GitHub account, a [Developer Sandbox](https://developers.redhat.com/developer-sandbox)
and `git`. You don't need Docker: OpenShift builds the images.

**1. Create the GitHub repository.** On GitHub, create an empty **public** repository
named `cards-payment-microservices`, without a README. Then, in this folder:

```bash
git init -b main
git add .
git commit -m "Cards payment demo"
git remote add origin https://github.com/YOUR_USER/cards-payment-microservices.git
git push -u origin main
```

If you have the GitHub command line tool, this replaces the web step and the last two
lines: `gh repo create cards-payment-microservices --public --source=. --push`

**2. Open a terminal that is logged in to your sandbox.** Pick one:

- **Nothing to install:** in the OpenShift console, press the `>_` icon at the top
  right. In that terminal, run
  `git clone https://github.com/YOUR_USER/cards-payment-microservices.git` and
  `cd cards-payment-microservices`.
- **Your own computer:** install `oc` (console, `?` menu, Command line tools). Then
  open the menu under your name, choose Copy login command, and paste the
  `oc login` line into your terminal. On Windows, use Git Bash.

**3. Deploy.**

```bash
bash scripts/deploy.sh
```

It creates a random database password, builds the three images, deploys everything
and prints two addresses: the demo page and the Topology view.

**4. Check it.** Use the demo page address from step 3:

```bash
bash scripts/smoke-test.sh https://YOUR-ROUTE
```

After you change code, push it to GitHub and run `bash scripts/deploy.sh` again.

## Two other ways to build the images

| Command | Who builds | Use it when |
| --- | --- | --- |
| `bash scripts/deploy.sh --local` | OpenShift, from the files in this folder | You are trying changes you haven't pushed, or the repository is private |
| `bash scripts/deploy.sh --docker` | Docker or Podman on your computer, then pushed to the OpenShift registry | You want to show a Docker image going into OpenShift |

## Deploy on every push with GitHub Actions

`.github/workflows/build-and-deploy.yaml` tests every push. To let it deploy too, run
this once with `oc` and [`gh`](https://cli.github.com) logged in:

```bash
bash scripts/connect-github.sh
```

It creates a service account limited to this one project and stores its token as a
GitHub secret. The token lasts 30 days at most. Run it again to renew it.

## Run it on your laptop

```bash
docker compose up --build
```

Then open http://localhost:8080.

## Things to show

| Show | Do this |
| --- | --- |
| Scaling | In Topology, select `authorizer`, Details, press the up arrow to 3. Press "Send 20 payments" and watch the pod names change. |
| Self-healing | Delete the `payments-api` pod. OpenShift starts a new one. |
| Failure isolation | Scale `authorizer` to 0 and pay. The payment is declined with code 91, and the rest keeps working. |
| Data survives | Delete the `database` pod. The payments are still there. |
| Network segmentation | `bash scripts/check-segmentation.sh`, then `oc apply -k openshift/segmentation`, then the check again. |
| A rule change without a new image | Change `APPROVAL_LIMIT` in the ConfigMap `authorizer-rules`, then `oc rollout restart deployment/authorizer`. |

[docs/demo-script.md](docs/demo-script.md) puts these in order for a live demo.

## If something goes wrong

| What you see | Why | Fix |
| --- | --- | --- |
| "Application is not available" the next morning | The sandbox scales everything to zero after 12 hours | `bash scripts/wake.sh` |
| `deploy.sh` says OpenShift can't read the branch | The repository is private or the branch isn't pushed | Make it public, or add `--local` |
| `exec format error` in a pod | The image was built for an Apple silicon Mac | Use `bash scripts/push-images.sh`, which builds for the right processor |
| "You are not logged in" | Sandbox login tokens expire | Copy the login command again |
| The page is up but the database shows "Not answering" | The database pod is still starting | Wait a few seconds. If it stays, run `oc logs deployment/database` |

Remove everything, including the stored payments: `bash scripts/undeploy.sh`

## How card data is handled

- The page sends a token such as `tok_visa`. Nobody can type a real card number.
- Only `payments-api` looks up the test number, and it never logs or stores it. The
  database keeps the brand and the last four digits.
- The database password is random, lives in an OpenShift Secret and is never in Git.
- Containers run without root and without extra privileges.

This is a teaching demo. It is not PCI DSS compliant and has no user login, so anyone
with the address can send test payments.
