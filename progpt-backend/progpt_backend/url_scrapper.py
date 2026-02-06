import requests

from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

# initialize the set of links (unique links)
internal_urls = set()
external_urls = set()
# number of urls visited so far will be stored here
total_urls_visited = 0
all_urls = []


def is_valid(url):
    """
    Checks whether `url` is a valid URL.
    """

    parsed = urlparse(url)
    return bool(parsed.netloc) and bool(parsed.scheme)


def is_base_url(url):
    parsed_url = urlparse(url)
    print(parsed_url)
    if parsed_url.path == '/':
        return True
    else:
        return False


def get_all_website_links(url):
    """
    Returns all URLs that is found on `url` in which it belongs to the same website
    """
    # all URLs of `url`
    urls = set()
    # domain name of the URL without the protocol
    domain_name = urlparse(url).netloc
    try:
        soup = BeautifulSoup(requests.get(url).content, 'html.parser')
        for a_tag in soup.findAll('a'):
            href = a_tag.attrs.get('href')
            if href == '' or href is None:
                # href empty tag
                continue
            href = urljoin(url, href)
            parsed_href = urlparse(href)
            # remove URL GET parameters, URL fragments, etc.
            href = (
                parsed_href.scheme
                + '://'
                + parsed_href.netloc
                + parsed_href.path
            )
            if not is_valid(href):
                # not a valid URL
                continue
            if href in internal_urls:
                # already in the set
                continue
            if domain_name not in href:
                # external link
                # if href not in external_urls:
                #     print(f'External link: {href}')
                #     external_urls.add(href)
                continue
            # print(f'Internal link: {href}')
            urls.add(href)
            internal_urls.add(href)
    except requests.exceptions.RequestException as e:
        print(f'Error: {e}')
    return urls


def crawl(url, max_urls=250):
    """
    Crawls a web page and extracts all links.
    You'll find all links in `external_urls` and `internal_urls` global set variables.
    params:
        max_urls (int): number of max urls to crawl, default is 30.
    """
    global total_urls_visited
    total_urls_visited += 1
    # print(f'Crawling: {url}')
    links = get_all_website_links(url)

    # add unique URLs to the list
    all_urls.extend(link for link in links if link not in all_urls)
    # print(len(all_urls))
    for link in links:
        if total_urls_visited > max_urls:
            print('max url reached')
            break
        crawl(link, max_urls=max_urls)
    # print(all_urls)
    return all_urls
