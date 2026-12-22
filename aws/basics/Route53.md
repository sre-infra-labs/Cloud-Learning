# Amazon Route 53

Amazon Route 53 is AWS's managed DNS service. It translates domain names such as
`www.example.com` into IP addresses or other AWS endpoints. It also registers domains,
checks the health of endpoints, and routes traffic based on rules.

The name refers to DNS port 53. The service is global, so there is no Region to select
for hosted zones or records.

```
User browser
   │  www.example.com?
   ▼
Route 53 (resolver / authoritative DNS)
   │  looks up record set in hosted zone
   ▼
A record ──► 54.12.34.56 (EC2 / Elastic IP)
CNAME    ──► my-alb-123.ap-south-1.elb.amazonaws.com
ALIAS    ──► d111111abcdef8.cloudfront.net
```

---

## Basic concepts

| Term                    | Meaning                                                                                                                                                        |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **DNS**                 | Domain Name System. Maps names to values such as IP addresses.                                                                                                 |
| **Domain name**         | A human-readable name, for example `example.com`.                                                                                                              |
| **Domain registration** | Buying or transferring a domain through Route 53, or pointing a domain you own at Route 53.                                                                    |
| **Hosted zone**         | A container for DNS records for one domain. Public hosted zones answer on the internet. Private hosted zones answer only inside linked VPCs.                   |
| **Name server (NS)**    | The four Route 53 servers listed in a hosted zone. The domain registrar must point to them.                                                                    |
| **Record set**          | One DNS record, such as an A or CNAME record, with a name, type, value and TTL.                                                                                |
| **TTL**                 | Time to live. How long resolvers cache a record before asking again.                                                                                           |
| **A record**            | Maps a name to an IPv4 address.                                                                                                                                |
| **AAAA record**         | Maps a name to an IPv6 address.                                                                                                                                |
| **CNAME record**        | Maps a name to another name. Cannot be used at the zone apex (`example.com`).                                                                                  |
| **Alias record**        | Route 53 specific. Points a name to an AWS resource such as an ELB, CloudFront, S3 website or API Gateway. Can be used at the zone apex. Free for AWS targets. |
| **MX record**           | Mail exchange. Routes email for the domain.                                                                                                                    |
| **TXT record**          | Free text. Used for verification and SPF, DKIM and DMARC email settings.                                                                                       |
| **NS record**           | Lists the name servers for a zone.                                                                                                                             |
| **SOA record**          | Start of authority. Holds zone metadata such as the primary name server and serial number.                                                                     |
| **SRV record**          | Points to a service and port, for example for SIP or LDAP.                                                                                                     |
| **CAA record**          | Certificate Authority Authorization. Restricts which CAs can issue certificates for the domain.                                                                |
| **Health check**        | Probes an endpoint (HTTP, HTTPS, TCP) or another health check, and reports whether it is healthy.                                                              |
| **Routing policy**      | Decides which answer a query gets: simple, weighted, latency, failover, geolocation, geoproximity, multivalue or IP-based.                                     |
| **Traffic flow**        | A visual editor for building complex routing policies, stored as a policy record.                                                                              |
| **Resolver**            | The service that answers DNS queries from a VPC. Route 53 Resolver includes inbound and outbound endpoints for hybrid DNS.                                     |
| **Resolver rule**       | Forwards queries for a domain to a specific DNS server, such as an on-premises server.                                                                         |
| **DNSSEC**              | Adds cryptographic signing to DNS responses, so resolvers can detect tampered answers.                                                                         |
| **DNS Firewall**        | Filters outbound DNS queries from a VPC against domain lists.                                                                                                  |
| **Query logging**       | Logs DNS queries to CloudWatch Logs.                                                                                                                           |
| **Propagation**         | The time for changes to spread to resolvers around the world. Controlled mostly by TTL.                                                                        |
| **Delegation**          | Giving a subdomain to another hosted zone, often in a different account.                                                                                       |
| **Apex (root) domain**  | The bare domain, such as `example.com`, with no subdomain.                                                                                                     |

---

## Hosted zone types

| Type    | Answers queries from                | Typical use                                      |
| ------- | ----------------------------------- | ------------------------------------------------ |
| Public  | The internet                        | Websites, APIs, email                            |
| Private | Only the VPCs you associate with it | Internal names such as `db.internal.example.com` |

---

## Routing policies

| Policy        | What it does                                                          | Typical use                                    |
| ------------- | --------------------------------------------------------------------- | ---------------------------------------------- |
| Simple        | Returns one value, or several values in random order                  | Single web server                              |
| Weighted      | Splits traffic by weight, for example 90% to v1 and 10% to v2         | Canary releases, A/B tests                     |
| Latency-based | Returns the Region with the lowest latency for the user               | Multi-Region applications                      |
| Failover      | Primary answer while healthy, secondary answer when the primary fails | Disaster recovery                              |
| Geolocation   | Answers by the user's country or continent                            | Content licensing, language settings           |
| Geoproximity  | Shifts traffic by distance, with an optional bias                     | Moving load between Regions                    |
| Multivalue    | Returns up to eight healthy records, with health checks               | Simple load spreading without a load balancer  |
| IP-based      | Answers by the client's IP range                                      | Serving different endpoints to ISPs or offices |

---

## Usages

- **Domain registration and DNS hosting** for websites, APIs and email.
- **Pointing names at AWS resources** such as an Elastic IP, an Application Load Balancer, CloudFront or an S3 static website.
- **High availability:** failover records send users to a standby site when the primary fails.
- **Global performance:** latency-based records send users to the nearest Region.
- **Gradual releases:** weighted records send a small share of traffic to a new version.
- **Private names inside a VPC:** private hosted zones resolve internal service names.
- **Hybrid DNS:** Route 53 Resolver forwards queries between AWS and on-premises networks.
- **Verification:** TXT records prove domain ownership for certificates, email and third-party tools.

---

## Benefits

- **Managed and highly available:** AWS runs the DNS servers, and Route 53 offers a 100% availability SLA.
- **Integrated with AWS:** alias records point to AWS resources without a fixed IP, and they follow the resource when it changes.
- **Health-aware routing:** health checks remove unhealthy endpoints from answers automatically.
- **Global:** one service, no Region to choose for hosted zones.
- **Security options:** DNSSEC, DNS Firewall, query logging and CAA records.
- **Infrastructure as code:** hosted zones and records can be created with CloudFormation, CDK or Terraform.
- **Pay per use:** charged per hosted zone, per query and per health check. Alias queries to AWS resources are not charged.

---

## Limitations

- **Propagation is not instant.** Changes take effect as the TTL on each resolver expires, so keep TTL low before a planned change.
- **CNAME cannot be used at the apex.** Use an alias record instead.
- **Costs add up.** Each hosted zone and health check has a monthly fee, and every query is billed.
- **Public DNS is visible to everyone.** Do not put private hostnames in public zones.
- **Health checks need open paths.** Health checkers come from the internet, so security groups and firewalls must allow them.
- **Domain transfers take time.** Transferring a domain in can take several days and may be locked for 60 days after a registration or transfer.
- **Not a load balancer.** Multivalue and weighted routing do not check the full application, and clients can cache answers despite low TTL.
- **Zone delegation must be right.** If the NS records at the registrar do not match the hosted zone, the domain stops resolving.
- **Limits on records and zones.** Quotas apply per zone and per account. Check the current values before a large migration.

---

## Multi-region web server behind one DNS name

An Application Load Balancer (ALB) can use several target groups, but only inside its own
region. An ALB, its target groups and its targets must all be in the same region, so one ALB
cannot serve users on several continents. The usual design is one ALB per region, with Route 53
choosing the closest one for each user.

```
            www.example.com  (one name)
                    │
         Route 53 (latency or geolocation routing,
                   health checks on each ALB)
    ┌───────────────┼────────────────┬─────────────────┐
    ▼               ▼                ▼                 ▼
ALB us-east-1   ALB eu-west-1   ALB ap-south-1   ALB sa-east-1 ...
    │               │                │                 │
 target group    target group     target group      target group
 (EC2 web)       (EC2 web)        (EC2 web)         (EC2 web)
```

### Options for the DNS layer

| Option                           | How it chooses a region                                   | Notes                                                                                                  |
| -------------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Latency-based records            | The region with the lowest latency for the user           | Simplest choice. Each regional ALB gets an alias record with the same name and its own set identifier. |
| Geolocation records              | The user's continent or country                           | Exact control over which continent goes to which ALB. Add a default record for unmatched locations.    |
| AWS Global Accelerator           | Anycast static IPs route users to the nearest healthy ALB | Fixed IPs and fast failover. Costs more than Route 53 alone.                                           |
| CloudFront with multiple origins | Edge location, with origin groups for failover            | Good for cacheable content. Less suited to dynamic applications.                                       |

### Setup checklist

1. **Build the stack in each region.** VPC, EC2 instances, target group, ALB and listener. The
   CloudFormation template can be deployed once per region with `--region`.
2. **Create a certificate in each region.** Each ALB needs its own ACM certificate for
   `www.example.com`, issued in the same region as the ALB.
3. **Create health checks.** Attach a Route 53 health check to each ALB, so unhealthy regions are
   removed from answers.
4. **Create alias records.** Use the same name in each record, with a unique set identifier and
   the region for latency records. Set "Evaluate target health" to true.
5. **Add a default record** (for geolocation only), so users outside the mapped areas still get
   an answer.
6. **Keep the content in sync.** Decide where the data lives: for example, S3 with cross-region
   replication, or a database with cross-region replicas.

### Recommendation

For a first setup, use latency-based alias records to one ALB per region, with a health check on
each. Add geolocation only when you need to control which continent goes to which region.

### Cost and limits to remember

- Each ALB has an hourly charge, plus the EC2, data transfer and storage costs of each region.
- Each region needs its own VPC, certificate and load balancer. Quotas apply per region.
- Health checks and latency or geolocation records are billed per record and per check.

---

## Keywords to remember

`DNS`, `Hosted zone`, `Public hosted zone`, `Private hosted zone`, `NS`, `SOA`, `A`, `AAAA`,
`CNAME`, `Alias`, `MX`, `TXT`, `SRV`, `CAA`, `TTL`, `Apex`, `Health check`, `Failover`,
`Weighted`, `Latency`, `Geolocation`, `Geoproximity`, `Multivalue`, `Traffic flow`,
`Route 53 Resolver`, `Inbound endpoint`, `Outbound endpoint`, `Resolver rule`, `DNSSEC`,
`DNS Firewall`, `Query logging`, `Propagation`, `Delegation`, `Domain registration`.

---

## Practice scenarios

Use a domain you own, or practice with a private hosted zone so nothing is exposed.
Note the record TTL before each change. Delete any hosted zones and health checks when you finish,
because they are billed monthly.

1. **Private hosted zone.** Create a private hosted zone for `internal.test` and associate it with
   your default VPC. Add an A record for `app.internal.test` that points to a private IP. Resolve the
   name from an EC2 instance in that VPC with `nslookup` or `dig`.

2. **Public record for the EC2 instance.** Create a public hosted zone for a domain you own. Point
   `www` at the Elastic IP from `nginx-web-server.yaml` with an A record. Check it with
   `dig www.yourdomain.com` after the TTL expires.

3. **Alias to a load balancer.** Put an Application Load Balancer in front of two EC2 instances.
   Create an alias record at the apex (`yourdomain.com`) that points to the load balancer. Explain
   why a CNAME would not work here.

4. **Health check and failover.** Create two web servers in different Availability Zones or Regions.
   Add a health check on the primary, then create primary and secondary failover records. Stop the
   primary web server and see DNS answers change.

5. **Weighted canary.** Create two records with the same name, one with weight 90 and one with
   weight 10. Resolve the name many times with a loop of `dig` and count the answers.

6. **Latency-based records.** Deploy the same simple web page in two Regions, then create latency
   records for both. Test from a machine in each area and check which answer is returned.

7. **Geolocation fallback.** Create a geolocation record for one country and a default record for
   everyone else. Use a VPN or a second network to test the two answers.

8. **Email records.** Add MX, SPF (TXT) and DKIM records for a domain you own. Use an online checker
   to confirm they are read correctly.

9. **Delegation to a subdomain.** Create a hosted zone for `dev.yourdomain.com`, then copy its NS
   records into the parent zone as an NS record set. Confirm that the subdomain resolves.

10. **Query logging.** Turn on query logging for a public hosted zone. Send a few queries with `dig`,
    then find the entries in CloudWatch Logs.

11. **TTL and propagation.** Change the TTL of a record to 60 seconds, change its value, and measure
    how long it takes for `dig` to show the new answer from two different networks.

12. **Infrastructure as code.** Write the hosted zone and an A record in CloudFormation, deploy the
    stack, then delete it. Compare the result with the records you created by hand in scenario 2.
    The `nginx-web-server.yaml` template in the `Cloudformation` folder is a good starting point.

13. **DNS Firewall (optional).** Create a domain list with one blocked domain and attach it to a
    rule group for a VPC. Try to resolve the blocked domain from an instance in that VPC.

14. **Clean-up exercise.** List all hosted zones, health checks and records in your account, then
    delete the ones you created. Confirm that the domain registration, if you made one, is still
    under your control.
