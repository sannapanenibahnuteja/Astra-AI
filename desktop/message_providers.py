"""Bounded Gmail and Instagram API adapters. Message contents are untrusted data."""
import base64
from email.message import EmailMessage
from email.utils import getaddresses
from html import unescape
import re
from urllib.parse import quote

from desktop.service_accounts import request_json


def object_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_\-=:]{1,240}', value):
        raise ValueError('Select an observed message or conversation ID.')
    return quote(value, safe='')


def text_part(payload):
    kind = payload.get('mimeType', '')
    data = payload.get('body', {}).get('data', '')
    if kind in ('text/plain', 'text/html') and data:
        try:
            text = base64.urlsafe_b64decode(data + '=' * (-len(data) % 4)).decode('utf-8', errors='replace')
        except ValueError:
            return ''
        if kind == 'text/html':
            text = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', '', text, flags=re.S | re.I)
            text = unescape(re.sub('<[^>]+>', ' ', text))
        return text[:6000]
    children = payload.get('parts', [])[:20]
    plain = [part for part in children if part.get('mimeType') == 'text/plain']
    return '\n'.join(text_part(part) for part in (plain or children))[:6000]


def gmail_message(value):
    payload = value.get('payload', {})
    headers = {h['name'].lower(): h['value'] for h in payload.get('headers', []) if 'name' in h and 'value' in h}
    return {'id': value['id'], 'thread_id': value.get('threadId', ''),
            'from': headers.get('from', '')[:500], 'to': headers.get('to', '')[:500],
            'reply_to': headers.get('reply-to', headers.get('from', ''))[:500],
            'subject': headers.get('subject', '')[:500], 'date': headers.get('date', '')[:100],
            'message_id': headers.get('message-id', '')[:500],
            'text': text_part(payload), 'labels': value.get('labelIds', [])}


def address(value):
    if not isinstance(value, str) or any(c in value for c in '\r\n') or len(value) > 320:
        raise ValueError('Use a single valid email address.')
    parsed_list = getaddresses([value])
    if len(parsed_list) != 1:
        raise ValueError('Use a single recipient.')
    _, parsed = parsed_list[0]
    if not re.fullmatch(r'[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+', parsed):
        raise ValueError('Give the full recipient email address.')
    return parsed


class Gmail:
    service = 'gmail'

    def __init__(self, accounts, scope, connection):
        self.connection = connection
        self.accounts, self.scope = accounts, scope

    def call(self, method, path, data=None, params=None):
        return request_json(method, 'https://gmail.googleapis.com/gmail/v1/users/me/' + path,
                            token=self.accounts.token(self.scope, self.service, self.connection), data=data, params=params)

    def read(self, identity):
        return gmail_message(self.call('GET', 'messages/' + object_id(identity), params={'format': 'full'}))

    def search(self, query, limit=6):
        result = self.call('GET', 'messages', params={'q': query or 'in:inbox', 'maxResults': limit})
        messages = []
        for item in result.get('messages', [])[:limit]:
            message = self.read(item['id'])
            message['text'] = message['text'][:1000]
            messages.append(message)
        return messages

    def labels(self):
        return self.call('GET', 'labels').get('labels', [])[:100]

    def post_message(self, spec, draft=False):
        message = EmailMessage()
        message['To'] = address(spec['recipient'])
        message['From'] = self.accounts.get(self.scope, self.service)['name']
        message['Subject'] = spec['subject']
        message.set_content(spec['body'])
        remote = {}
        if spec.get('original'):
            original = spec['original']
            if original['message_id']:
                message['In-Reply-To'] = original['message_id']
                message['References'] = original['message_id']
            remote['threadId'] = original['thread_id']
        remote['raw'] = base64.urlsafe_b64encode(message.as_bytes()).decode()
        result = self.call('POST', 'drafts' if draft else 'messages/send',
                           {'message': remote} if draft else remote)
        if not result.get('id'):
            raise ValueError('Gmail did not return a confirmation ID.')
        return result['id']

    def manage(self, identity, operation, label=''):
        path = 'messages/' + object_id(identity)
        if operation in ('trash', 'restore'):
            value = self.call('POST', path + ('/trash' if operation == 'trash' else '/untrash'), {})
            expected = operation == 'trash'
            if value.get('id') != identity or 'labelIds' not in value or ('TRASH' in value['labelIds']) != expected:
                raise ValueError('Gmail did not confirm the requested trash change.')
            return
        changes = {'archive': ([], ['INBOX']), 'read': ([], ['UNREAD']), 'unread': (['UNREAD'], []),
                   'star': (['STARRED'], []), 'unstar': ([], ['STARRED']),
                   'label': ([label], []), 'unlabel': ([], [label])}
        add, remove = changes[operation]
        value = self.call('POST', path + '/modify', {'addLabelIds': add, 'removeLabelIds': remove})
        labels = value.get('labelIds', [])
        if value.get("id") != identity or "labelIds" not in value or any(item not in labels for item in add) or any(item in labels for item in remove):
            raise ValueError('Gmail did not confirm the requested label change.')
