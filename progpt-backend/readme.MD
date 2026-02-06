# Project Setup Guide

## Prerequisites

Before setting up the project, ensure the following configurations are in place:

1. **Create a `.env` file** in the root folder and make sure to use:
   - `DATABASE_HOST = "db"`
2. Use the following configurations in `settings.py`:
   - `LOCAL_BROKER_URL = "sqs://sqs:9324"`

## Installation & Setup

Follow these steps to set up the project environment:

### 1. Install Required Tools

- **Docker Desktop**: Install Docker Desktop on your system.
- **VS Code Extension**: Install the **Dev Containers** extension in VS Code.

### 2. Start the Docker Container

Run the following command to build and start the container:

```sh
 docker compose up --build
```

### 3. Open the Dev Container

1. Press **Cmd/Ctrl + Shift + P** in VS Code.
2. Select **Dev Containers: Open Folder in Container**.
3. Wait for the container to open.
4. If an issue occurs, a prompt will appear—click on **More Actions** and select **Rebuild Container** from the menu.

### 4. Start the Server

Once the container is running successfully, you can proceed with starting the server.

## Important Note

After setup, ensure that you **run migration commands** to create the necessary tables in the database:

```sh
python manage.py migrate
```

This will ensure that the database schema is correctly applied.

After that run the below command to load subscription plans in PlansAndFeature table

```sh
python manage.py loadplan
```

Happy coding! 🚀

Credits: Aaditya Kanjolia @aadityakanjolia4
