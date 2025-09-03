from rest_framework import status, permissions
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from django.contrib.auth import get_user_model
from django.db.models import Q, Max, Subquery, OuterRef
from .models import *
from .serializers import *
from django.contrib.auth import authenticate, login, logout

User = get_user_model()

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.validated_data['user']
        login(request, user)
        token, created = Token.objects.get_or_create(user=user)
        return Response({
            'token': token.key,
            'user': UserSerializer(user).data
        })
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def register_view(request):
    serializer = RegisterSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        token = Token.objects.create(user=user)
        return Response({
            'token': token.key,
            'user': UserSerializer(user).data
        }, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

@api_view(['POST'])
def logout_view(request):
    logout(request)
    return Response({'message': 'Logged out successfully'})

class UserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        users = User.objects.exclude(id=request.user.id)
        serializer = UserSerializer(users, many=True)
        return Response(serializer.data)
    
class DirectChatView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Get all direct chats where the user is either user1 or user2
        direct_chats = DirectChat.objects.filter(
            Q(user1=request.user) | Q(user2=request.user)
        )
        
        # Annotate with the timestamp of the last message
        last_message_subquery = Message.objects.filter(
            Q(chat=OuterRef('id')) | Q(group_chat=OuterRef('id'))
        ).order_by('-timestamp').values('timestamp')[:1]
        
        direct_chats = direct_chats.annotate(
            last_message_time=Subquery(last_message_subquery)
        )
        
        # Order by last message time (descending), then by updated_at
        direct_chats = direct_chats.order_by(
            '-last_message_time', 
            '-updated_at'
        )
        
        serializer = DirectChatSerializer(
            direct_chats, 
            many=True, 
            context={'request': request}
        )
        
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        other_user_id = request.data.get('user_id')
        if not other_user_id:
            return Response({'error': 'user_id is required'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            other_user = User.objects.get(id=other_user_id)
        except User.DoesNotExist:
            return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)
        
        if other_user == request.user:
            return Response({'error': 'Cannot create chat with yourself'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Check if chat already exists (in either user1-user2 or user2-user1 order)
        chat = DirectChat.objects.filter(
            Q(user1=request.user, user2=other_user) | 
            Q(user1=other_user, user2=request.user)
        ).first()

        if not chat:
            # Create new chat - ensure consistent ordering (lower ID first or similar)
            # You can choose any consistent ordering strategy
            if request.user.id < other_user.id:
                user1 = request.user
                user2 = other_user
            else:
                user1 = other_user
                user2 = request.user
            
            chat = DirectChat.objects.create(user1=user1, user2=user2)

        serializer = DirectChatSerializer(chat, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

class GroupChatView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        name = request.data.get('name')
        user_ids = request.data.get('created_at', [])

        if not name:
            return Response({'error': 'Group name is required'}, status=status.HTTP_400_BAD_REQUEST)

        if request.user.id not in user_ids:
            user_ids.append(request.user.id)

        users = User.objects.filter(id__in=user_ids)
        if users.count() < 3:
            return Response({'error': 'Group chat must have at least 2 members'}, status=status.HTTP_400_BAD_REQUEST)

        chat = GroupChat.objects.create(chat_type='group', name=name)
        chat.created_at.set(users)
        chat.save()

        serializer = GroupChatSerializer(chat, context={'request': request})
        return Response(serializer.data)

class MessageView(APIView):
    permission_classes = [IsAuthenticated]

    def get_chat_instance(self, chat_id, user):
        """Get chat instance and check user membership"""
        # Try direct chat first
        try:
            direct_chat = DirectChat.objects.get(id=chat_id)
            if direct_chat.user1 == user or direct_chat.user2 == user:
                return direct_chat, 'direct'
        except DirectChat.DoesNotExist:
            pass
        
        # Try group chat
        try:
            group_chat = GroupChat.objects.get(id=chat_id)
            if group_chat.members.filter(id=user.id).exists():
                return group_chat, 'group'
        except GroupChat.DoesNotExist:
            pass
        
        return None, None

    def get(self, request, chat_id):
        chat_instance, chat_type = self.get_chat_instance(chat_id, request.user)
        
        if not chat_instance:
            return Response(
                {'error': 'Access denied or chat not found'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Get messages based on chat type
        if chat_type == 'direct':
            messages = Message.objects.filter(chat=chat_instance)
        else:
            messages = Message.objects.filter(group_chat=chat_instance)
        
        messages = messages.select_related('sender').order_by('timestamp')
        serializer = MessageSerializer(messages, many=True)
        return Response(serializer.data)
    
    def post(self, request, chat_id):
        chat_instance, chat_type = self.get_chat_instance(chat_id, request.user)
        
        if not chat_instance:
            return Response(
                {'error': 'Access denied or chat not found'}, 
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Prepare message data
        message_data = request.data.copy()
        message_data['sender'] = request.user.id
        
        if chat_type == 'direct':
            message_data['chat'] = chat_instance.id
        else:
            message_data['group_chat'] = chat_instance.id
        
        serializer = MessageSerializer(data=message_data)
        if serializer.is_valid():
            message = serializer.save(sender=request.user)
            return Response(
                MessageSerializer(message).data, 
                status=status.HTTP_201_CREATED
            )
        return Response(
            serializer.errors, 
            status=status.HTTP_400_BAD_REQUEST
        )