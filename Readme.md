# NETREPLAY
### Network Failure Replay and Learning Simulator

NETREPLAY is an educational network simulation platform designed to help students understand network failures, routing behavior, and network performance through interactive experiments.

The system allows users to create or select network scenarios, simulate network conditions, observe network behavior, and analyze performance metrics. It aims to make networking concepts more practical by connecting theoretical knowledge with visual simulations and measurable results.

## Objectives

- Simulate network topologies and different network conditions.
- Demonstrate network failures and their effects on connectivity.
- Explore primary and backup paths during network disruptions.
- Analyze network performance using measurable metrics.
- Visualize simulation events and results through a user-friendly interface.
- Provide an educational environment for experimenting with networking concepts.

## Core Features

- **Topology Configuration:** Define network devices, links, and connections.
- **Network Simulation:** Execute predefined network scenarios.
- **Failure Simulation:** Introduce link failures and observe their effects.
- **Path Analysis:** Compare primary and backup network paths.
- **Performance Metrics:** Measure and analyze network behavior.
- **Event Timeline:** Present simulation events in chronological order.
- **Visualization:** Display network topology, events, and performance results.

## Technology Stack

| Component | Technology |
|---|---|
| Network Simulation | Mininet |
| Backend | To be finalized |
| Frontend | To be finalized |
| Programming Language | Python, C++ |
| Data Exchange | JSON |
| Version Control | Git & GitHub |

## Project Architecture

NETREPLAY is divided into three main components:

1. **Simulation Layer:** Responsible for constructing network topologies, executing scenarios, and collecting simulation events.
2. **Backend and Metrics Layer:** Processes simulation results, validates data, and calculates performance metrics.
3. **Frontend Layer:** Provides the user interface for configuring scenarios and visualizing network behavior.

The components communicate through a shared JSON-based data format.

## Project Structure

```text
NETREPLAY/
│
├── simulation/          # Network simulation and topology execution
│
├── backend/             # Backend logic and metrics processing
│
├── frontend/            # User interface and visualization
│
├── docs/                # Documentation and shared specifications
│   └── event-schema.md
│
├── scenarios/           # Network scenario configurations
│
├── results/             # Simulation results and metrics
│
├── README.md
└── .gitignore
```

*The directory structure will evolve as development progresses.*

## Team Responsibilities

| Member | Responsibility |
|---|---|
| Member A | Network Simulation |
| Member B | Backend and Metrics |
| Member C | Frontend and Documentation |

## Development Workflow

The project is being developed collaboratively using Git and GitHub.

- Each member works on their assigned component.
- Shared JSON schemas define communication between components.
- Changes are committed and pushed to the central repository.
- Integration and testing are performed throughout development.

## Project Status

**