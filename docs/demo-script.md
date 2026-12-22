# Demo script: a card payment app on OpenShift

About 6 minutes. Audience: technical sellers and pre-sales.

**One message:** the platform that runs a customer's migrated VMs can also run the
next version of the same application as containers, with scaling, recovery and
segmentation built in.

## Before you present

- [ ] `bash scripts/wake.sh` on the day. The sandbox stops the demo after 12 hours.
- [ ] `bash scripts/smoke-test.sh https://YOUR-ROUTE` ends with "All 13 checks passed".
- [ ] `oc delete -k openshift/segmentation --ignore-not-found`, so step 5 has a "before".
- [ ] `authorizer` is at 1 pod.
- [ ] Two browser tabs open: the demo page and the Topology view. A terminal, logged in.
- [ ] A recording of a full run, as the backup.
- [ ] No login token or user name you don't want seen on the shared screen.

## The run

| Min | Do | Say |
| --- | --- | --- |
| 0:00 | Show Topology. Point at each circle. | "Asterion Bank's payment app: frontend, two backend services, database. The same three tiers you would draw for three VMs." |
| 1:00 | On the page, pay with Visa 1111, then with Visa 9995. | "One approved, code 00. One declined, code 51. The line shows the path the payment took." |
| 1:45 | In Topology, scale `authorizer` to 3. Press "Send 20 payments". | "Three pods share the work. No new VM, no load balancer change." |
| 2:45 | Delete the `payments-api` pod. Refresh the page. | "I removed a running service. The platform noticed and replaced it." |
| 3:30 | Scale `authorizer` to 0 and pay. Scale it back to 1. | "One service is down. The customer gets a clean decline, code 91, not an error page." |
| 4:15 | Run `bash scripts/check-segmentation.sh`. Then `oc apply -k openshift/segmentation`. Run the check again. | "The web tier could reach the database. Four short rules later it can't. The rules are in Git, so audit can read them." |
| 5:30 | Back to Topology. | "Which of your customers runs a three-tier app like this today?" |

## Limits to state plainly

- **This is not a VM migration.** It shows the containerised end state. Use the
  migration recording for vSphere to OpenShift.
- **Edition matters.** OpenShift Virtualization Engine is a VM-only subscription and
  does not include application containers. Running this app needs an edition that does.
- **Network policies are not a full NSX replacement.** They cover traffic between
  workloads. Assess load balancing, gateway firewalls and VPN separately.
- **VMware Cloud Foundation 9 also runs containers next to VMs.** The point is what
  this platform does, not that others can't.
- **The sandbox is shared and runs in the cloud, not on Cisco hardware.** Don't quote
  speed from it.

## If a step fails

Say "let me show you the recording" and switch. Don't debug live.
