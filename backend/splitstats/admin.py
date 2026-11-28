"""Private review data and explicit, idempotent bulk-link administration."""

from .identity import alias_names, check_alias, registrations
from .model import Problem, digest, identifier, label, name_key, require


def review(service, after="", include_linked=False):
    require(isinstance(after, str) and len(after) <= 256, "Invalid cursor.")
    known = registrations(service)
    rows, cursor = service.store.query_page("OBSERVEDNAMES#" + service.guild, after, 50)
    result = []
    for key, row in rows:
        if row.get("isBot") is True:
            continue
        matches = [
            v
            for v in known
            if key in {name_key(n) for n in alias_names(v["spelling"])}
            and (not v.get("from") or v["from"] <= row["lastSeen"])
            and (not v.get("to") or row["lastSeen"] < v["to"])
        ]
        owners = sorted({v["discordId"] for v in matches})
        if len(owners) == 1 and not row.get("ambiguous") and not include_linked:
            continue
        result.append(
            {
                **row,
                "logName": row["gameName"][:20],
                "linkedDiscordIds": owners,
                "registeredNames": sorted({v["spelling"] for v in matches}),
            }
        )
    return {"names": result, "nextCursor": cursor}


def prepare_links(body, auth):
    require(
        isinstance(body, dict) and set(body) <= {"links", "dryRun"},
        "Invalid bulk request.",
    )
    require(type(body.get("dryRun", False)) is bool, "Invalid preview flag.")
    links = body.get("links")
    require(
        isinstance(links, list) and 1 <= len(links) <= 25,
        "Choose between 1 and 25 links.",
    )
    result, members = [], {}
    for link in links:
        require(
            isinstance(link, dict) and set(link) == {"discordId", "gameName"},
            "Invalid link row.",
        )
        label(link["gameName"])
        discord = link["discordId"]
        require(
            isinstance(discord, str) and discord.isdigit() and 5 <= len(discord) <= 24,
            "Invalid Discord ID.",
        )
        if discord not in members:
            member = auth.member(discord)
            require(
                not member.get("user", {}).get("bot"),
                "Bots cannot receive player statistics.",
            )
            members[discord] = auth.member_summary(member)
        result.append({**link, "displayName": members[discord]["displayName"]})
    require(
        len({name_key(v["gameName"]) for v in result}) == len(result),
        "A game name appears more than once in this batch.",
    )
    return result


def bulk(service, links, actor, request_id, dry_run=False):
    service.available()
    known, rows = registrations(service), []
    for index, link in enumerate(links):
        row = {
            **link,
            "index": index,
            "logName": alias_names(link["gameName"])[-1],
            "valid": True,
        }
        try:
            check_alias(service, link["gameName"], link["discordId"], known=known)
            known.append(
                {
                    "discordId": link["discordId"],
                    "spelling": link["gameName"],
                    "from": None,
                    "to": None,
                }
            )
        except Problem as error:
            row.update(valid=False, error=str(error))
        rows.append(row)
    if dry_run:
        return {"rows": rows, "valid": all(v["valid"] for v in rows), "dryRun": True}
    identifier(request_id)
    require(
        all(v["valid"] for v in rows),
        "A full name or truncated log name conflicts. Preview and resolve every row before saving.",
        409,
    )
    identity = {
        "actor": actor,
        "links": [
            {"gameName": v["gameName"], "discordId": v["discordId"]} for v in links
        ],
    }
    service.store.put("BULK#" + service.guild, request_id, identity, absent=True)
    require(
        service.store.get("BULK#" + service.guild, request_id) == identity,
        "Bulk request identity conflict.",
        409,
    )
    jobs = []
    for link in links:
        job_id = (
            "bulk-"
            + digest([actor, request_id, link["gameName"], link["discordId"]])[:48]
        )
        body = {"action": "link", **link, "reason": "Reviewed web admin bulk link"}
        jobs.append({**link, **service.submit_admin(body, actor, job_id)})
    return {"jobs": jobs}


def batch_status(service, request_id):
    identifier(request_id)
    batch = service.store.get("BULK#" + service.guild, request_id)
    require(batch, "Batch not found.", 404)
    jobs = []
    for link in batch["links"]:
        job_id = (
            "bulk-"
            + digest([batch["actor"], request_id, link["gameName"], link["discordId"]])[
                :48
            ]
        )
        job = service.store.get("JOBS#" + service.guild, job_id) or {
            "status": "pending_dispatch"
        }
        jobs.append(
            {
                **link,
                "jobId": job_id,
                "status": job["status"],
                **({"reason": job["reason"]} if job.get("reason") else {}),
            }
        )
    return {"jobs": jobs}
