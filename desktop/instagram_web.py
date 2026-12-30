"""On-request Instagram Direct controls through the existing Edge accessibility stack."""
import re
import time
from urllib.parse import urlparse

from desktop import browser, windows


def direct_url(value):
    parsed = urlparse(value if '://' in value else 'https://' + value)
    if parsed.scheme != 'https' or parsed.hostname not in ('instagram.com', 'www.instagram.com'):
        return None
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        return None
    if not re.fullmatch(r'/direct/(?:inbox|t/[0-9]+)/?', parsed.path):
        return None
    return 'https://www.instagram.com' + parsed.path.rstrip('/') + '/'


class InstagramWeb:
    def __init__(self, preferred=None):
        self.preferred = preferred

    def _page(self):
        from pywinauto import Desktop
        item = browser.select_window('', self.preferred)
        wrapper = Desktop(backend='uia').window(handle=item['handle']).wrapper_object()
        nodes = [node for node in windows.accessible_descendants(wrapper, depth=25)[:2000]
                 if node.is_visible() and not getattr(node.element_info, 'is_password', False)]
        addresses = []
        for node in nodes:
            if node.element_info.control_type != 'Edit' or 'address' not in node.element_info.name.casefold():
                continue
            # Accept only browser chrome, never an address pasted into a web form.
            current = node
            in_document = False
            for _ in range(12):
                if current.element_info.control_type == 'Document':
                    in_document = True
                    break
                if current.element_info.control_type == 'Window': break
                try:
                    current = current.parent()
                except Exception:
                    break
                if current is None:
                    break
            if in_document or not current or current.element_info.control_type != 'Window':
                continue
            try:
                value = node.iface_value.CurrentValue
            except Exception:
                continue
            address = direct_url(value)
            if address:
                addresses.append(address)
        if len(set(addresses)) != 1:
            raise ValueError('Open Instagram Direct in Edge and select the conversation you want Bob to read.')
        documents = [node for node in nodes if node.element_info.control_type == 'Document']
        if not documents:
            raise ValueError('Instagram has not exposed readable page content. Finish signing in and try again.')
        document = documents[0]
        contents = [node for node in windows.accessible_descendants(document, depth=22)[:1600]
                    if node.is_visible() and not getattr(node.element_info, 'is_password', False)]
        return item, wrapper, addresses[0], contents

    def read(self, expected=''):
        with windows.com_thread():
            item, _, url, nodes = self._page()
            if expected and url != expected:
                raise ValueError('The selected Instagram conversation changed. Read it again before replying.')
            rows = [{'text': node.element_info.name[:600], 'type': node.element_info.control_type}
                    for node in nodes if node.element_info.name
                    and node.element_info.control_type in ('Text', 'Button', 'Hyperlink', 'Edit', 'Header')]
            thread = re.search(r'/direct/t/([0-9]+)/', url)
            return {'id': thread[1] if thread else 'inbox', 'url': url, 'window': item['title'],
                    'visible_content': rows[-100:],
                    'limited': 'Only loaded, accessible page content is available. Scroll or select another chat to read more.'}

    @staticmethod
    def _composer(nodes):
        choices = [node for node in nodes if node.element_info.control_type == 'Edit'
                   and re.fullmatch(r'message(?:\.\.\.|…)?|message to .+', node.element_info.name.strip(), re.I)
                   and node.is_enabled()]
        if len(choices) != 1:
            raise ValueError('Instagram did not expose one editable Message field. Continue in Edge and try again.')
        return choices[0]

    def send(self, expected_url, body):
        with windows.com_thread():
            _, wrapper, url, nodes = self._page()
            if url != expected_url or '/direct/t/' not in url:
                raise ValueError('The Instagram chat changed. Review a new reply before sending.')
            composer = self._composer(nodes)
            if composer.iface_value.CurrentValue.strip():
                raise ValueError('Instagram already has unsent text. Review it in Edge before sending through Bob.')
            before = sum(node.element_info.name.strip() == body.strip() for node in nodes)
            wrapper.set_focus()
            composer.iface_value.SetValue(body)
            if composer.iface_value.CurrentValue != body:
                raise ValueError('Instagram did not retain the reply text. Check the draft in Edge.')
            _, _, current_url, nodes = self._page()
            if current_url != expected_url or self._composer(nodes).iface_value.CurrentValue != body:
                raise ValueError('The chat changed after filling the reply. Check the unsent text in Edge.')
            send = browser.match_control([node for node in nodes if node.element_info.control_type == 'Button'
                                          and node.is_enabled()], 'Send')
            send.iface_invoke.Invoke()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                _, _, current_url, nodes = self._page()
                after = sum(node.element_info.name.strip() == body.strip() for node in nodes)
                if (current_url == expected_url and not self._composer(nodes).iface_value.CurrentValue.strip()
                        and after > before):
                    return 'visible-in-conversation'
                time.sleep(.2)
            raise ValueError('Instagram did not expose a verifiable send result. Check the conversation before sending again.')
