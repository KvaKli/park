import java.sql.*;
import java.util.Set;

public final class Park {
    public enum Result { ADMITTED, NOT_OPEN, NOT_QUALIFIED, INVALID_TICKET, HEIGHT_TOO_LOW }

    public record Request(String id, long ride, long operator, String code, int height, long at) {
        public Request {
            if (id.isBlank() || code.isBlank() || height < 1 || height > 250 || at <= 0) {
                throw new IllegalArgumentException("Invalid admission request");
            }
        }
    }

    public record Summary(long admitted, long refused) {}
    record Saved(Request request, Result result) {}
    record Ride(String status, int minimum) {}
    record Ticket(long ride, long expires, String status) {}

    interface Repository {
        Saved saved(String id) throws SQLException;
        Ride ride(long id) throws SQLException;
        boolean hasOperator(long id) throws SQLException;
        Long qualification(long operator, long ride) throws SQLException;
        Ticket ticket(String code) throws SQLException;
        void save(Request request, Result result) throws SQLException;
        void setStatus(long ride, String old, String next, long at) throws SQLException;
        Summary summary(long ride, long start, long end) throws SQLException;
    }

    @FunctionalInterface
    interface Transaction<T> {
        T run(Repository repository) throws SQLException;
    }

    interface Store {
        <T> T write(Transaction<T> action) throws SQLException;
        Summary summary(long ride, long start, long end) throws SQLException;
    }

    interface AdmissionPolicy {
        Result evaluate(Repository repo, Request request, Ride ride) throws SQLException;
    }

    static abstract class CheckedRidePolicy implements AdmissionPolicy {
        @Override public final Result evaluate(Repository repo, Request req, Ride ride)
                throws SQLException {
            if (!ride.status().equals("OPEN")) return Result.NOT_OPEN;
            Long expires = repo.qualification(req.operator(), req.ride());
            if (expires == null || req.at() >= expires) return Result.NOT_QUALIFIED;
            Ticket ticket = repo.ticket(req.code());
            if (ticket == null || ticket.ride() != req.ride() || req.at() >= ticket.expires()
                    || !ticket.status().equals("PAID")) return Result.INVALID_TICKET;
            return physicalCheck(req, ride);
        }

        protected abstract Result physicalCheck(Request request, Ride ride);
    }

    static final class MinimumHeightPolicy extends CheckedRidePolicy {
        @Override protected Result physicalCheck(Request request, Ride ride) {
            return request.height() < ride.minimum() ? Result.HEIGHT_TOO_LOW : Result.ADMITTED;
        }
    }

    static final class ParkService {
        private final Store store;
        private final AdmissionPolicy policy;

        ParkService(Store store, AdmissionPolicy policy) {
            this.store = store;
            this.policy = policy;
        }

        Result admit(Request request) throws SQLException {
            return store.write(repo -> {
                Saved saved = repo.saved(request.id());
                if (saved != null) {
                    if (!request.equals(saved.request())) {
                        throw new IllegalArgumentException("Request ID belongs to another request");
                    }
                    return saved.result();
                }
                Ride ride = requireRide(repo, request.ride());
                if (!repo.hasOperator(request.operator())) {
                    throw new IllegalArgumentException("Unknown operator");
                }
                Result result = policy.evaluate(repo, request, ride);
                repo.save(request, result);
                return result;
            });
        }

        boolean status(long rideId, String next, long at) throws SQLException {
            if (at <= 0 || !Set.of("OPEN", "CLOSED", "MAINTENANCE").contains(next)) {
                throw new IllegalArgumentException("Invalid status or time");
            }
            return store.write(repo -> {
                Ride ride = requireRide(repo, rideId);
                if (ride.status().equals(next)) return false;
                repo.setStatus(rideId, ride.status(), next, at);
                return true;
            });
        }

        Summary summary(long ride, long start, long end) throws SQLException {
            if (start <= 0 || start >= end) throw new IllegalArgumentException("Invalid interval");
            return store.summary(ride, start, end);
        }

        private Ride requireRide(Repository repo, long id) throws SQLException {
            Ride ride = repo.ride(id);
            if (ride == null) throw new IllegalArgumentException("Unknown attraction");
            return ride;
        }
    }

    static final class SqliteStore implements Store {
        private final String url;
        SqliteStore(String path) { url = "jdbc:sqlite:" + path; }

        private Connection open() throws SQLException {
            Connection connection = DriverManager.getConnection(url);
            try (Statement statement = connection.createStatement()) {
                statement.execute("PRAGMA foreign_keys = ON");
                statement.execute("PRAGMA busy_timeout = 5000");
                return connection;
            } catch (SQLException failure) {
                connection.close();
                throw failure;
            }
        }

        @Override public <T> T write(Transaction<T> action) throws SQLException {
            try (Connection connection = open(); Statement control = connection.createStatement()) {
                control.execute("BEGIN IMMEDIATE");
                try {
                    T result = action.run(new SqliteRepository(connection));
                    control.execute("COMMIT");
                    return result;
                } catch (SQLException | RuntimeException | Error failure) {
                    try {
                        control.execute("ROLLBACK");
                    } catch (SQLException rollbackError) {
                        failure.addSuppressed(rollbackError);
                    }
                    throw failure;
                }
            }
        }

        @Override public Summary summary(long ride, long start, long end) throws SQLException {
            try (Connection connection = open()) {
                return new SqliteRepository(connection).summary(ride, start, end);
            }
        }
    }

    static final class SqliteRepository implements Repository {
        private final Connection db;
        SqliteRepository(Connection db) { this.db = db; }

        private PreparedStatement prepare(String sql, Object... parameters) throws SQLException {
            PreparedStatement statement = db.prepareStatement(sql);
            try {
                for (int i = 0; i < parameters.length; i++) {
                    statement.setObject(i + 1, parameters[i]);
                }
                return statement;
            } catch (SQLException failure) {
                statement.close();
                throw failure;
            }
        }

        private int update(String sql, Object... parameters) throws SQLException {
            try (PreparedStatement statement = prepare(sql, parameters)) {
                return statement.executeUpdate();
            }
        }

        @Override public Saved saved(String id) throws SQLException {
            String sql = "SELECT attraction_id,operator_id,ticket_input,height_cm,requested_at,"
                    + "result FROM admission_log WHERE request_id=?";
            try (var stmt = prepare(sql, id); var row = stmt.executeQuery()) {
                if (!row.next()) return null;
                Request request = new Request(id, row.getLong(1), row.getLong(2),
                        row.getString(3), row.getInt(4), row.getLong(5));
                return new Saved(request, Result.valueOf(row.getString(6)));
            }
        }

        @Override public Ride ride(long id) throws SQLException {
            try (var stmt = prepare("SELECT status,min_height_cm FROM attraction WHERE id=?", id);
                 var row = stmt.executeQuery()) {
                return row.next() ? new Ride(row.getString(1), row.getInt(2)) : null;
            }
        }

        @Override public boolean hasOperator(long id) throws SQLException {
            try (var stmt = prepare("SELECT id FROM operator WHERE id=?", id);
                 var row = stmt.executeQuery()) {
                return row.next();
            }
        }

        @Override public Long qualification(long operator, long ride) throws SQLException {
            try (var stmt = prepare("SELECT valid_until FROM qualification"
                    + " WHERE operator_id=? AND attraction_id=?", operator, ride);
                 var row = stmt.executeQuery()) {
                return row.next() ? row.getLong(1) : null;
            }
        }

        @Override public Ticket ticket(String code) throws SQLException {
            try (var stmt = prepare("SELECT attraction_id,valid_until,status FROM ticket WHERE code=?", code);
                 var row = stmt.executeQuery()) {
                return row.next() ? new Ticket(row.getLong(1), row.getLong(2), row.getString(3)) : null;
            }
        }

        @Override public void save(Request req, Result result) throws SQLException {
            String accepted = null;
            if (result == Result.ADMITTED) {
                if (update("UPDATE ticket SET status='USED' WHERE code=? AND status='PAID'",
                        req.code()) != 1) throw new SQLException("Ticket state changed");
                accepted = req.code();
            }
            update("INSERT INTO admission_log(request_id,attraction_id,operator_id,ticket_input,"
                            + "height_cm,requested_at,result,accepted_ticket) VALUES(?,?,?,?,?,?,?,?)",
                    req.id(), req.ride(), req.operator(), req.code(), req.height(), req.at(),
                    result.name(), accepted);
        }

        @Override public void setStatus(long ride, String old, String next, long at) throws SQLException {
            update("UPDATE attraction SET status=? WHERE id=?", next, ride);
            update("INSERT INTO status_event(attraction_id,changed_at,old_status,new_status)"
                    + " VALUES(?,?,?,?)", ride, at, old, next);
        }

        @Override public Summary summary(long ride, long start, long end) throws SQLException {
            String sql = "SELECT count(CASE WHEN result='ADMITTED' THEN 1 END),"
                    + "count(CASE WHEN result<>'ADMITTED' THEN 1 END) FROM admission_log"
                    + " WHERE attraction_id=? AND requested_at>=? AND requested_at<?";
            try (var stmt = prepare(sql, ride, start, end); var row = stmt.executeQuery()) {
                if (!row.next()) throw new SQLException("Missing summary row");
                return new Summary(row.getLong(1), row.getLong(2));
            }
        }
    }

    public static void main(String[] args) throws SQLException {
        if (args.length < 2) throw new IllegalArgumentException(
                "Usage: Park DATABASE admit|status|summary ARGUMENTS");
        ParkService park = new ParkService(new SqliteStore(args[0]), new MinimumHeightPolicy());
        switch (args[1]) {
            case "admit" -> {
                requireLength(args, 8);
                System.out.println(park.admit(new Request(args[2], number(args[3]), number(args[4]),
                        args[5], Integer.parseInt(args[6]), number(args[7]))));
            }
            case "status" -> {
                requireLength(args, 5);
                System.out.println(park.status(number(args[2]), args[3], number(args[4])));
            }
            case "summary" -> {
                requireLength(args, 5);
                Summary result = park.summary(number(args[2]), number(args[3]), number(args[4]));
                System.out.printf("ADMITTED=%d REFUSED=%d%n", result.admitted(), result.refused());
            }
            default -> throw new IllegalArgumentException("Unknown operation");
        }
    }

    private static long number(String value) { return Long.parseLong(value); }

    private static void requireLength(String[] args, int expected) {
        if (args.length != expected) throw new IllegalArgumentException("Wrong number of arguments");
    }
}
