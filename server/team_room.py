"""The team room, put together. Start here: Room(ports), then start() inside the server loop."""

import time

from team_chat import ChatService
from team_job_control import JobControl
from team_job_views import JobViews
from team_jobs import JobService
from team_kit import Kit, Ports, Refused
from team_loop import RoomLoop
from team_replies import ReplyService
from team_turn import TurnService

__all__ = ["Ports", "Refused", "Room"]


class Room:
    def __init__(self, ports, clock=time.time):
        self.kit = Kit(ports, clock)
        self.turns = TurnService(self.kit)
        self.replies = ReplyService(self.kit, self.turns)
        self.jobs = JobService(self.kit, self.turns)
        self.chat = self.replies.chat = ChatService(self.kit, self.replies, lambda: self.jobs.wake())
        self.control = JobControl(self.kit, self.jobs, self.chat)
        self.views = JobViews(self.kit, self.control, self.turns, self.chat)
        self.loop = RoomLoop(self.kit, self.turns, self.replies, self.jobs)
        self.post = self.kit.post

    def start(self):
        self.loop.start()

    async def close(self):
        await self.kit.close()
