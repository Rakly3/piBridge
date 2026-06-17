This guide is written for any agent with access to the user's system terminal to interact with `Pi` coding agent.
**But the same principle can be applied to almost any LLM interface**, not just `Pi`. The way to do it just differs in every case and the difficulty + ToS also play a role. `Pi` has a very open and permissive interface and works with almost all API's _and_ subscriptions.

It is possible to make persistent bi-directional bridges between different interfaces as well.

The main point I'm trying to make here is that you don't need entire apps and harnesses to do things.
Often people switch between 2 or more fully installed interfaces because each offers a part of what they need. Pulling in requirements that can be compromised at any point, or even the custom interface might be compromised, leave security gaps, break, require private data or keys. Some even have telemetry in them. Switching interfaces all the time also isn't fun or productive, while you can simply use the tools you already use instead.


There is a way to have an Agent fully operate Cursor IDE / VSCode / Windsurf, and similar. It's just a lot more hands on to build.
**But here's a hint:** Ask your agent how to run Cursor IDE in 'dev mode'. Once in 'dev mode', have it take a look at the 'DOM' and ask to figure out how to send a message to a Cursor agent chat. From there you can pretty much figure out how to do _almost_ anything you can do, and a lot can also be made simply by using keybound commands (eg F1).