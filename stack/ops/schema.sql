whenever sqlerror exit failure
create table if not exists feed_line (
  order_id number(10) not null,
  line_no  number(4)  not null,
  amount   number(12,2) not null,
  constraint feed_line_pk primary key (order_id, line_no));
prompt schema ready
exit
