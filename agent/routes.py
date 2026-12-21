"""Chat routes. Only a web login may use them, because saying yes here can approve an expensive order."""
import asyncio
import json

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import genie
from api import auth
from api.auth import get_db, web_token
from api.errors import ServiceError

router = APIRouter(prefix="/api/chat")
chat_limit = auth.RateLimit(12)  # for each user
busy: set[int] = set()  # users with a turn in progress
tasks: set[asyncio.Task] = set()  # keeps running turns from being garbage collected


class DishButton(BaseModel):
    """The Add button on a dish card."""
    dish_id: str = Field(max_length=40)
    replace_cart: bool = False
    max_total: float | None = Field(default=None, ge=0, le=100000, description="A higher budget the user accepted")
    max_eta_min: int | None = Field(default=None, ge=1, le=600, description="A longer wait the user accepted")


class ChatIn(BaseModel):
    message: str = Field(default="", max_length=1000)
    confirm: str | None = Field(default=None, max_length=100, description="The confirmation id, when the Confirm button is pressed")
    voice: bool = Field(default=False, description="The message was spoken, so it cannot place an order")
    dish: DishButton | None = None
    review: bool = Field(default=False, description="The Review order button")


@router.get("")
def history(token=Depends(web_token), db=Depends(get_db)) -> dict:
    messages, pending = genie.load_chat(db, token.user_id)
    return {"messages": messages, "waiting": genie.waiting_for(pending)}


@router.delete("", status_code=204)
def new_chat(token=Depends(web_token), db=Depends(get_db)):
    genie.save_chat(db, token.user_id, [], None)


@router.post("")
async def chat(data: ChatIn, authorization: str = Header(), token=Depends(web_token)):
    """Send one message. The reply is a stream of server-sent events."""
    user_id = token.user_id
    button = {"dish": data.dish and data.dish.model_dump()} if data.dish or data.review else None
    if not data.message.strip() and not data.confirm and not button:
        raise ServiceError("EMPTY_MESSAGE", "Type a message first.", 422)
    if user_id in busy:
        raise ServiceError("BUSY", "Genie is still answering your last message.")
    chat_limit.hit(str(user_id))

    events: asyncio.Queue = asyncio.Queue()
    busy.add(user_id)

    async def work():
        """Runs apart from the response, so closing the page does not cut a turn in half."""
        try:
            usage = await genie.run_turn(user_id, authorization.partition(" ")[2], data.message.strip(), data.confirm, events.put, button, data.voice)
            await events.put({"type": "done", "usage": usage})
        except Exception as error:
            print("chat turn failed:", repr(error), flush=True)
            await events.put({"type": "error", "message": "Something went wrong. Please try again."})
        finally:
            busy.discard(user_id)
            await events.put(None)
    task = asyncio.create_task(work())
    tasks.add(task)
    task.add_done_callback(tasks.discard)

    async def send():
        while (event := await events.get()) is not None:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
    return StreamingResponse(send(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
