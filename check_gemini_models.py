from services.gemini_service import _get_clients

clients = _get_clients()

if not clients:
    print("Gemini API keys not found. Check your .env file.")

else:
    for index, client in enumerate(clients, start=1):

        print(f"\n--- Gemini client {index} ---")

        try:
            models = client.models.list()

            for model in models:
                name = getattr(model, "name", "")

                if "flash" in name.lower():
                    print(name)

        except Exception as e:
            print("Could not list models:", str(e))