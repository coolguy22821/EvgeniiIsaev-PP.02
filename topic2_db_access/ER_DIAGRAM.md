# ER-диаграмма базы данных

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : assigned
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : included
    USERS ||--o{ APPLICATIONS : submits
    USERS ||--o{ AUDIT_LOG : performs

    USERS {
        int id PK
        string username UK
        string password_hash
        string full_name
        string group_name
    }
    ROLES {
        int id PK
        string name UK
        string description
    }
    PERMISSIONS {
        int id PK
        string code UK
        string description
    }
    USER_ROLES {
        int user_id FK
        int role_id FK
    }
    ROLE_PERMISSIONS {
        int role_id FK
        int permission_id FK
    }
    APPLICATIONS {
        int id PK
        int student_id FK
        string title
        string description
        string status
        datetime created_at
    }
    AUDIT_LOG {
        int id PK
        int user_id FK
        string action
        string object_type
        int object_id
        string details
        datetime created_at
    }
```
