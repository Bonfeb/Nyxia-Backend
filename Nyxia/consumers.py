import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from channels.exceptions import StopConsumer
from .models import *
from django.utils import timezone

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.chat_type = self.scope['url_route']['kwargs']['chat_type']
        self.chat_id = self.scope['url_route']['kwargs']['chat_id']
        self.chat_group_name = f'chat_{self.chat_type}_{self.chat_id}'
        
        if not self.scope['user'].is_authenticated or not await self.has_chat_access():
            await self.close()
            return
        
        await self.mark_user_online(True)
        await self.channel_layer.group_add(self.chat_group_name, self.channel_name)
        await self.accept()
    
    async def disconnect(self, close_code):
        await self.mark_user_online(False)
        await self.channel_layer.group_discard(self.chat_group_name, self.channel_name)
    
    async def receive(self, text_data):
        data = json.loads(text_data)
        
        if data.get('type') == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))
            return
        
        message_content = data['message']
        
        message_id = await self.save_message(message_content)
        
        await self.channel_layer.group_send(
            self.chat_group_name,
            {
                'type': 'chat_message',
                'message': message_content,
                'sender': self.scope['user'].username,
                'sender_id': self.scope['user'].id,
                'message_id': message_id,
                'timestamp': str(await self.get_current_time())
            }
        )
    
    async def chat_message(self, event):
        try:
            await self.send(text_data=json.dumps({
                'id': event['message_id'],
                'encrypted_content': event['message'],
                'sender': {
                    'id': event['sender_id'],
                    'username': event['sender']
                },
                'timestamp': event['timestamp']
            }))
        except (BrokenPipeError, ConnectionResetError):
            await self.disconnect(1006)
            raise StopConsumer()
    
    @database_sync_to_async
    def has_chat_access(self):
        try:
            if self.chat_type == 'direct':
                chat = DirectChat.objects.get(id=self.chat_id)
                return self.scope['user'] in [chat.user1, chat.user2]
            else:
                chat = GroupChat.objects.get(id=self.chat_id)
                return chat.participants.filter(id=self.scope['user'].id).exists()
        except (DirectChat.DoesNotExist, GroupChat.DoesNotExist):
            return False
    
    @database_sync_to_async
    def save_message(self, encrypted_content):
        chat_model = DirectChat if self.chat_type == 'direct' else GroupChat
        chat = chat_model.objects.get(id=self.chat_id)
        
        message_data = {
            'message_type': self.chat_type,
            'sender': self.scope['user'],
            'encrypted_content': encrypted_content
        }
        
        if self.chat_type == 'direct':
            message_data['chat'] = chat
        else:
            message_data['group_chat'] = chat
        
        message = Message.objects.create(**message_data)
        chat.save()  # Update timestamp
        
        return str(message.id)
    
    @database_sync_to_async
    def get_current_time(self):
        return timezone.now()
    
    @database_sync_to_async
    def mark_user_online(self, online):
        user = User.objects.get(id=self.scope['user'].id)
        user.online = online
        user.save()