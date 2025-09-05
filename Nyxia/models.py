from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.core.exceptions import ValidationError
import uuid

# Custom User model extending AbstractUser
class User(AbstractUser):
    public_key = models.TextField(blank=True, null=True)
    online = models.BooleanField(default=False)
    
    def __str__(self):
        return self.username

class DirectChat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user1 = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chats_as_user1')
    user2 = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='chats_as_user2')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user1', 'user2'], name='unique_direct_chat')
        ]
    
    def __str__(self):
        return f"{self.user1.username} - {self.user2.username}"
    
    def get_other_user(self, current_user):
        if current_user == self.user1:
            return self.user2
        return self.user1
    
    def get_chat_name(self, current_user):
        other_user = self.get_other_user(current_user)
        return other_user.username

class GroupChat(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    admin = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='admin_groups')
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name='group_chats')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return self.name

class Message(models.Model):
    MESSAGE_TYPES = (
        ('direct', 'Direct Chat'),
        ('group', 'Group Chat'),
    )
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message_type = models.CharField(max_length=10, choices=MESSAGE_TYPES)
    chat = models.ForeignKey(DirectChat, on_delete=models.CASCADE, null=True, blank=True, related_name='messages')
    group_chat = models.ForeignKey(GroupChat, on_delete=models.CASCADE, null=True, blank=True, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    encrypted_content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['timestamp']

    def clean(self):
        if self.message_type == 'direct' and not self.chat:
            raise ValidationError("Direct messages must have a chat reference")
        if self.message_type == 'group' and not self.group_chat:
            raise ValidationError("Group messages must have a group_chat reference")
    
    def save(self, *args, **kwargs):
        # Ensure only one chat type is set
        if self.chat and self.group_chat:
            raise ValueError("Message cannot belong to both direct and group chat")
        if not self.chat and not self.group_chat:
            raise ValueError("Message must belong to either direct or group chat")
        
        # Set message type based on which chat is set
        if self.chat:
            self.message_type = 'direct'
        else:
            self.message_type = 'group'
            
        super().save(*args, **kwargs)
    
    def get_chat(self):
        if self.chat:
            return self.chat
        return self.group_chat