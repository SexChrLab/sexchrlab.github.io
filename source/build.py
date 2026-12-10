"""Build the static SexChrLab site from the editable files in this directory."""

import calendar
import csv
import json
import re
from datetime import date
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlencode, urlsplit

SOURCE = Path(__file__).resolve().parent
SITE = SOURCE.parent
SCHOLAR = "https://scholar.google.com/citations?user=lWqoF48AAAAJ&hl=en&sortby=pubdate"
DEFAULT_PROFILE_PHOTO = "https://upload.wikimedia.org/wikipedia/commons/a/a0/Human_male_karyotpe_high_resolution_-_Sex_chromosomes_cropped.png"
NAV = {
    "people": "People",
    "news": "News",
    "publications": "Publications",
    "data-and-software": "Data and Software",
}


def load_json(filename):
    return json.loads((SOURCE / filename).read_text(encoding="utf-8"))


def link(url, label, qualifier=""):
    context = f' aria-label="{escape(label + " — " + qualifier)}"' if qualifier else ""
    return f'<a href="{escape(url)}"{context}>{escape(label)}</a>'


def external_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Expected a public web link, got {url!r}")
    return url


def date_key(value):
    if not value:
        return (0, 0, 0)
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value):
        raise ValueError(f"Invalid date {value!r}. Use YYYY, YYYY-MM, or YYYY-MM-DD.")
    parts = [int(part) for part in value.split("-")]
    year, month, day = (parts + [0, 0])[:3]
    date(year, parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)
    return year, month, day


def time_tag(value):
    year, month, day = date_key(value)
    if not year:
        return "Date unavailable"
    label = str(year)
    if month:
        label = f"{calendar.month_name[month]} {day}, {year}" if day else f"{calendar.month_name[month]} {year}"
    return f'<time datetime="{value}">{label}</time>'


def load_publications():
    scholar_file = SOURCE / "scholar.csv"
    imported = scholar_file.is_file()
    source_file = scholar_file if imported else SOURCE / "selected-publications.csv"
    with source_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not any(field.strip().lower() == "title" for field in reader.fieldnames or []):
            raise ValueError(f"{source_file.name} needs a Title column.")
        records = []
        for row in reader:
            record = {
                key.strip().lower(): (value or "").strip()
                for key, value in row.items()
                if key is not None
            }
            if not record["title"]:
                continue
            record["date"] = record.get("date") or record.get("year", "")
            date_key(record["date"])
            records.append(record)
    if not records:
        raise ValueError(f"{source_file.name} contains no publication titles.")
    return sorted(records, key=lambda record: date_key(record["date"]), reverse=True), imported


def initials(person):
    return f'<span class="initials" aria-hidden="true">{escape(person["initials"])}</span>'


def portrait(person, root):
    photo = person.get("photo")
    if photo:
        url = root + photo
        style = "profile-photo"
    else:
        url = DEFAULT_PROFILE_PHOTO
        style = "profile-photo default-profile-photo"
    return f'<img class="{style}" src="{escape(url)}" alt="" width="112" height="112" referrerpolicy="no-referrer">'


def profile_path(person):
    return f'people/{person["slug"]}/'


def actions(links):
    return '<ul class="entry-actions">' + "".join(f"<li>{item}</li>" for item in links) + "</ul>"


def archive(entries):
    return '<ul class="archive-list">\n' + "\n".join(f"<li>{entry}</li>" for entry in entries) + "\n</ul>"


def publication(record):
    title = record["title"]
    venue = record.get("publication", "")
    authors = record.get("authors")
    access = []
    if record.get("pubmed"):
        access.append(link("https://pubmed.ncbi.nlm.nih.gov/" + record["pubmed"] + "/", "PubMed", title))
    url = record.get("url")
    if url and not (record.get("pubmed") and url == "https://pubmed.ncbi.nlm.nih.gov/" + record["pubmed"] + "/"):
        access.append(link(external_url(url), "Full text", title))
    elif not access:
        query = urlencode({"q": '"' + title + '"'})
        access.append(link("https://scholar.google.com/scholar?" + query, "Find on Google Scholar", title))
    metadata = (escape(venue) + " · " if venue else "") + time_tag(record["date"])
    byline = f'<p class="entry-byline">{escape(authors)}</p>' if authors else ""
    return f'<article><h2>{escape(title)}</h2><p class="entry-meta">{metadata}</p>{byline}{actions(access)}</article>'


def news_entry(post, people, root):
    person = people[post["person"]]
    person_link = f'<a href="{root + profile_path(person)}" aria-label="{escape(person["name"])}">{initials(person)}</a>'
    source = link(external_url(post["url"]), post["link_label"])
    return f'''<article class="news-row">{person_link}<div>
      <h2>{escape(post["title"])}</h2>
      <p class="entry-meta">{time_tag(post["date"])}</p>
      <p>{escape(post["summary"])}</p>
      <p>{source}</p>
    </div></article>'''


def resource_entry(item):
    title = item["title"]
    publication_context = f"search PubMed for {title}" if item.get("publication_search") else title
    links = [
        link(external_url(item["download"]), "Download", title),
        link(external_url(item["publication"]), "Publications", publication_context),
    ]
    return f'<article><h3>{escape(title)}</h3><p>{escape(item["description"])}</p>{actions(links)}</article>'


def page(route, title, content):
    root = "../" * len(route.strip("/").split("/")) if route else "./"
    current = route.split("/")[0]
    nav = "".join(
        f'<li><a href="{root}{slug}/"'
        + (' aria-current="page"' if current == slug else "")
        + f'>{label}</a></li>'
        for slug, label in NAV.items()
    )
    html = Template((SOURCE / "shell.html").read_text(encoding="utf-8")).substitute(
        root=root,
        nav=nav,
        title=escape(title + " | Sex Chromosome Lab" if route else title),
        main_class="wrap page" if route else "wrap",
        content=content,
    )
    destination = SITE / route / "index.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(html, encoding="utf-8")


def home(people, news, publications, resources):
    chips = "".join(
        f'<li><a class="initials" href="{profile_path(person)}" aria-label="{escape(person["name"])}">{escape(person["initials"])}</a></li>'
        for person in people
    )
    latest_news = "".join(f'<li><h3>{escape(item["title"])}</h3><p>{time_tag(item["date"])}</p></li>' for item in news[:2])
    latest_papers = "".join(f'<li><h3>{escape(item["title"])}</h3><p>{time_tag(item["date"])}</p></li>' for item in publications[:2])
    home_sections = (
        ("people", "People", f'<ul class="home-people">{chips}</ul>', "See all people"),
        ("news", "News", f'<ul class="entries">{latest_news}</ul>', "See all news"),
        ("publications", "Publications", f'<ul class="entries">{latest_papers}</ul>', "See all publications"),
        ("data-and-software", "Data and Software",
         f'<p class="section-link">{len(resources["Datasets"])} dataset records and {len(resources["Software"])} software projects.</p>',
         "Browse data and software"),
    )
    sections = "".join(
        f'<section class="section" aria-labelledby="{route}-heading"><h2 id="{route}-heading">{title}</h2>{body}'
        f'<p class="section-link">{link(route + "/", label)}</p></section>'
        for route, title, body, label in home_sections
    )
    tracks = "".join('<div class="track">' + "<span></span>" * count + "</div>" for count in (7, 5))
    page("", "Sex Chromosome Lab", f'''<div class="hero">
      <div class="intro">
        <p class="affiliation"><a href="https://irp.nih.gov/pi/melissa-wilson">Comparative Genomics and Reproductive Health · NHGRI</a></p>
        <h1>Sex Chromosome Lab</h1>
        <p>We study how sex chromosomes evolve and how sex-biased processes and population history shape genetic variation, genome function, and health.</p>
      </div>
      <div class="motif" aria-hidden="true">{tracks}</div>
    </div><div class="sections">{sections}</div>''')


def main():
    roster = load_json("people.json")
    people = {person["slug"]: person for person in roster}
    if len(roster) != len(people) or any(not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) for slug in people):
        raise ValueError("People must have unique lowercase, hyphenated slugs.")
    posts = sorted(load_json("news.json"), key=lambda post: date_key(post["date"]), reverse=True)
    publications, imported = load_publications()
    resources = load_json("resources.json")

    cards = []
    for person in roster:
        name = escape(person["name"])
        role = f'<p>{escape(person["role"])}</p>' if person.get("role") else ""
        bio = "".join(f'<p>{escape(part)}</p>' for part in person.get("bio", "").split("\n\n") if part)
        links = [link(external_url(item["url"]), item["label"]) for item in person.get("links", [])]
        cards.append(f'<li><a class="member-card" href="../{profile_path(person)}">{portrait(person, "../")}<h2 class="member-name">{name}</h2>{role}</a></li>')
        page(profile_path(person), person["name"], f'''<article class="profile">
          <p><a href="../">← All people</a></p>
          <header class="profile-header">{portrait(person, "../../")}<div><h1>{name}</h1>{role}</div></header>
          {bio or '<!-- Add a biography in source/people.json. -->'}
          {actions(links) if links else ''}
        </article>''')
    page("people", "People", '<h1>People</h1><ul class="people-grid">' + "".join(cards) + "</ul>")
    page("news", "News", "<h1>News</h1>" + archive(news_entry(post, people, "../") for post in posts))

    source_note = "Imported from Melissa Wilson’s Google Scholar profile." if imported else "Selected publications."
    page("publications", "Publications", f'<h1>Publications</h1><p class="page-intro">{source_note} '
         + link(SCHOLAR, "Melissa Wilson on Google Scholar") + "</p>" + archive(map(publication, publications)))

    groups = "".join(
        f'<section class="archive-group" id="{label.lower()}"><h2>{label}</h2>{archive(map(resource_entry, items))}</section>'
        for label, items in resources.items()
    )
    page("data-and-software", "Data and Software", "<h1>Data and Software</h1>" + groups)
    home(roster, posts, publications, resources)


if __name__ == "__main__":
    main()
