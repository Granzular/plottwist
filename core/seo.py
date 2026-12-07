from types import SimpleNamespace
from urllib.parse import urlsplit
from xml.etree import ElementTree

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.http import HttpResponse
from django.urls import reverse
from django.views.decorators.http import require_GET


class PublicSitemap(Sitemap):
    protocol = 'https'
    changefreq = 'monthly'
    priority = 0.6

    def items(self):
        return ('public_home', 'user_guide', 'about', 'contact', 'privacy', 'terms')

    def location(self, item):
        return reverse(f'core:{item}')

    def get_urls(self, page=1, site=None, protocol=None):
        site = SimpleNamespace(domain=urlsplit(settings.SITE_URL).netloc, name='plottwist')
        return super().get_urls(page=page, site=site, protocol='https')


@require_GET
def sitemap_xml(request):
    root = ElementTree.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for entry in PublicSitemap().get_urls():
        node = ElementTree.SubElement(root, 'url')
        ElementTree.SubElement(node, 'loc').text = entry['location']
        if entry.get('lastmod'):
            ElementTree.SubElement(node, 'lastmod').text = entry['lastmod'].isoformat()
        if entry.get('changefreq'):
            ElementTree.SubElement(node, 'changefreq').text = entry['changefreq']
        if entry.get('priority') is not None:
            ElementTree.SubElement(node, 'priority').text = str(entry['priority'])
    content = ElementTree.tostring(root, encoding='utf-8', xml_declaration=True)
    return HttpResponse(content, content_type='application/xml; charset=utf-8')


@require_GET
def robots_txt(request):
    content = (
        'User-agent: *\n'
        'Allow: /\n'
        'Disallow: /account/\n'
        'Disallow: /workspace/\n'
        'Disallow: /run/\n'
        'Disallow: /results/\n'
        'Disallow: /admin/\n'
        f'Sitemap: {settings.SITE_URL}/sitemap.xml\n'
    )
    return HttpResponse(content, content_type='text/plain; charset=utf-8')
