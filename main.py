import socket  # noqa: F401
import threading
import time
from collections import defaultdict, deque
from app import streams
import copy

def handle_resp_str_with_decode(resp_str):
    resp_str = resp_str.decode("utf-8")
    lines_iter = iter(resp_str.splitlines())
    while True:
        line = next(lines_iter)
        if line[0] == '*':
            # array
            arr = []
            count = ''
            line = line[1:]
            while line and line[0].isdigit():
                count += line[0]
                line = line[1:]
            count = int(count)
            for _ in range(count):
                line = next(lines_iter)
                if line[0] == '$':
                    count = ''
                    line = line[1:]
                    while line and line[0].isdigit():
                        count += line[0]
                        line = line[1:]
                    count = int(count)
                    arr.append(next(lines_iter))
            return arr

def create_resp_str_from_arr(resp_str):
    st = '*'
    st += str(len(resp_str))
    st += '\r\n'
    for i in range(len(resp_str)):
        elem = resp_str[i]
        if type(elem) == list:
            st += create_resp_str_from_arr(elem)
        else:
            st += f'${len(str(elem))}\r\n'
            st += f'{elem}\r\n'
    return st

def handle_client(connection, addr, addr_connection_hm, server_queue_hm, client_lists_hm, radix_tree_hm, radix_tree_values_hm, client_hashmap, clients_waiting_xread):
    while True:
        data = connection.recv(1024)
        if not data:
            break
        arr_from_resp = handle_resp_str_with_decode(data)
        if arr_from_resp[0] == 'ECHO':
            string_to_return = f"${len(arr_from_resp[1])}\r\n{arr_from_resp[1]}\r\n"
            connection.sendall(string_to_return.encode("utf-8"))
        elif arr_from_resp[0] == 'PING':
            pong_str = '+PONG\r\n'
            connection.sendall(pong_str.encode("utf-8"))
        elif arr_from_resp[0] == 'SET':
            curr_time = time.time_ns() // 1_000_000
            key = arr_from_resp[1]
            value = arr_from_resp[2]
            if len(arr_from_resp) == 5:
                if arr_from_resp[3] == 'PX':
                    mult = 1
                if arr_from_resp[3] == 'EX':
                    mult = 1000
                client_hashmap[key] = {
                    "expiry" : curr_time + mult * int(arr_from_resp[4]),
                    "value" : value
                }
            else:
                client_hashmap[key] = {
                    "value" : value
                }
            string_to_return = '+OK\r\n'
            connection.sendall(string_to_return.encode("utf-8"))
        elif arr_from_resp[0] == 'GET':
            curr_time = time.time_ns() // 1_000_000
            key = arr_from_resp[1]
            if key in client_hashmap:
                value = client_hashmap[key]['value']
                if 'expiry' in client_hashmap[key]:
                    if curr_time < client_hashmap[key]['expiry']:
                        string_to_return = f"${len(value)}\r\n{value}\r\n"
                    else:
                        string_to_return = '$-1\r\n'
                else:
                    string_to_return = f"${len(value)}\r\n{value}\r\n"
            else:
                string_to_return = '$-1\r\n'
            connection.sendall(string_to_return.encode("utf-8"))
        elif arr_from_resp[0] == 'TYPE':
            key = arr_from_resp[1]
            if key in client_hashmap:
                value = client_hashmap[key]['value']
                string_to_return = f"+string\r\n"
            elif key in radix_tree_hm:
                string_to_return = f"+stream\r\n"
            else:
                string_to_return = f"+none\r\n"
            connection.sendall(string_to_return.encode("utf-8"))    

        elif arr_from_resp[0] == 'RPUSH':
            list_key = arr_from_resp[1]
            values = arr_from_resp[2:]
            client_lists_hm[list_key].extend(values)
            string_to_return = f':{len(client_lists_hm[list_key])}\r\n'
            connection.sendall(string_to_return.encode("utf-8"))
            handle_server_queue_blpop(server_queue_hm, client_lists_hm, addr_connection_hm, True)
        elif arr_from_resp[0] == 'LPUSH':
            list_key = arr_from_resp[1]
            values = arr_from_resp[2:][::-1]
            client_lists_hm[list_key] = values + client_lists_hm[list_key]
            string_to_return = f':{len(client_lists_hm[list_key])}\r\n'
            connection.sendall(string_to_return.encode("utf-8"))
            handle_server_queue_blpop(server_queue_hm, client_lists_hm, addr_connection_hm, True)

        elif arr_from_resp[0] == 'LPOP':
            list_key = arr_from_resp[1]
            if len(arr_from_resp) > 2:
                num_remove = int(arr_from_resp[2])
            else:
                num_remove = 1
            if len(client_lists_hm[list_key]) > 0:
                popped_elems = client_lists_hm[list_key][:num_remove]
                client_lists_hm[list_key] = client_lists_hm[list_key][num_remove:]
                if num_remove > 1:
                    string_to_return = create_resp_str_from_arr(popped_elems)
                else:
                    string_to_return = f"${len(popped_elems[0])}\r\n{popped_elems[0]}\r\n"
            else:
                string_to_return = '$-1\r\n'
            connection.sendall(string_to_return.encode("utf-8"))
        elif arr_from_resp[0] == 'LLEN':
            list_key = arr_from_resp[1]
            string_to_return = f':{len(client_lists_hm[list_key])}\r\n'
            connection.sendall(string_to_return.encode("utf-8"))
        elif arr_from_resp[0] == 'LRANGE':
            list_key = arr_from_resp[1]
            start = int(arr_from_resp[2])
            end = int(arr_from_resp[3])
            if start < 0:
                start = max(0, len(client_lists_hm[list_key]) - abs(start))
            if end < 0:
                end = max(0, len(client_lists_hm[list_key]) - abs(end))
            if len(client_lists_hm[list_key]) == 0 or start >= len(client_lists_hm[list_key]) or start > end:
                arr = []
            else:
                arr = client_lists_hm[list_key][start:end + 1]
            string_to_return = create_resp_str_from_arr(arr)
            connection.sendall(string_to_return.encode("utf-8"))
        elif arr_from_resp[0] == 'BLPOP':
            curr_time = time.time_ns() // 1_000_000
            list_key = arr_from_resp[1]
            timeout = float(arr_from_resp[2])
            num_remove = 1
            if len(client_lists_hm[list_key]) > 0:
                popped_elems = client_lists_hm[list_key][:num_remove]
                client_lists_hm[list_key] = client_lists_hm[list_key][num_remove:]
                if num_remove > 1:
                    string_to_return = create_resp_str_from_arr(popped_elems)
                else:
                    arr = [list_key, popped_elems[0]]
                    string_to_return = create_resp_str_from_arr(popped_elems)
                    connection.sendall(string_to_return.encode("utf-8"))
            else:
                server_queue_hm[list_key].append([addr, timeout, timeout * 1000 + curr_time, False])

        ## Streams
        elif arr_from_resp[0] == 'XADD':
            stream_name = arr_from_resp[1]
            stream_key = arr_from_resp[2]
            dict_elements = arr_from_resp[3:]
            keys = [dict_elements[i] for i in range(len(dict_elements)) if i % 2 == 0]
            values = [dict_elements[i] for i in range(len(dict_elements)) if i % 2 == 1]
            dict_to_add = {key : value for key, value in zip(keys, values)}
            if stream_key == '*':
                ms = time.time_ns() // 1_000_000
                if stream_name not in radix_tree_hm or (stream_name in radix_tree_hm and not radix_tree_hm[stream_name].startswith(f'{ms}-')):
                    stream_key = f"{ms}-0"
                    string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                    streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)
                else:
                    mx_seq_number = radix_tree_hm[stream_name].get_max_after_prefix(f'{ms}-')
                    next_seq_number = int(mx_seq_number) + 1
                    stream_key = f"{ms}-{next_seq_number}"
                    string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                    streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)
            else:
                key_components = stream_key.split('-')
                ms = key_components[0]
                seq_number = key_components[1]
                if seq_number == '*':
                    if stream_name not in radix_tree_hm:
                        if ms == '0':
                            stream_key = f"{ms}-1"
                        else:
                            stream_key = f"{ms}-0"
                        string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                        streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)
                    elif not radix_tree_hm[stream_name].startswith(f'{ms}-'):
                        if ms == '0':
                            stream_key = f"{ms}-1"
                        else:
                            stream_key = f"{ms}-0"
                        string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                        streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)
                    else:
                        mx_seq_number = radix_tree_hm[stream_name].get_max_after_prefix(f'{ms}-')
                        next_seq_number = int(mx_seq_number) + 1
                        stream_key = f"{ms}-{next_seq_number}"
                        string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                        streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)
                else:
                    if stream_name not in radix_tree_hm and stream_key < '0-1':
                        string_to_return = "-ERR The ID specified in XADD must be greater than 0-0\r\n"
                    elif stream_name in radix_tree_hm:
                        curr_radix_tree_mx_key = radix_tree_hm[stream_name].latest_key
                        curr_radix_tree_mx_key_components = curr_radix_tree_mx_key.split('-')
                        ms_curr = curr_radix_tree_mx_key_components[0]
                        seq_number_curr = curr_radix_tree_mx_key_components[1]
                        if stream_key < '0-1':
                            string_to_return = "-ERR The ID specified in XADD must be greater than 0-0\r\n"
                        elif ms_curr > ms:
                            string_to_return = f"-ERR The ID specified in XADD is equal or smaller than the target stream top item\r\n"
                        elif ms_curr == ms and seq_number <= seq_number_curr:
                            string_to_return = "-ERR The ID specified in XADD is equal or smaller than the target stream top item\r\n"
                        else:
                            string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                            streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)

                    else:
                        string_to_return = f"${len(stream_key)}\r\n{stream_key}\r\n"
                        streams.add_elem_to_stream(radix_tree_hm, radix_tree_values_hm, stream_key, stream_name, dict_to_add, connection)
            handle_server_queue_xread(radix_tree_hm, radix_tree_values_hm, clients_waiting_xread, True)
                
            connection.sendall(string_to_return.encode("utf-8"))

        elif arr_from_resp[0] == 'XRANGE':
            stream_name = arr_from_resp[1]
            from_stream_key = arr_from_resp[2]
            to_stream_key = arr_from_resp[3]
            if '*' in from_stream_key:
                from_stream_key = f"{from_stream_key}-0"
            if '*' in to_stream_key:
                to_stream_key = f"{to_stream_key}-"
            if to_stream_key == '+':
                res_arr = radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, from_stream_key.split('-')[0], from_stream_key.split('-')[1], '')         
                max_ms = radix_tree_hm[stream_name].max_ms
                for id in range(int(from_stream_key.split('-')[0]) + 1, max_ms + 1):
                    res_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, str(id), '', '')
            elif from_stream_key == '-':
                res_arr = []
                min_ms = radix_tree_hm[stream_name].min_ms
                for id in range(min_ms, int(to_stream_key.split('-')[0])):
                    res_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, str(id), '', '')
                res_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, to_stream_key.split('-')[0], '', to_stream_key.split('-')[1])         
            elif to_stream_key.split('-')[0] == from_stream_key.split('-')[0]:
                res_arr = radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, to_stream_key.split('-')[0], from_stream_key.split('-')[1], to_stream_key.split('-')[1])
            else:
                res_arr = radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, from_stream_key.split('-')[0], from_stream_key.split('-')[1], '')
                for id in range(int(from_stream_key.split('-')[0]) + 1, int(to_stream_key.split('-')[0])):
                    res_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, str(id), '', '')
                res_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, to_stream_key.split('-')[0], '', to_stream_key.split('-')[1])
            string_to_return = create_resp_str_from_arr(res_arr)
            connection.sendall(string_to_return.encode("utf-8"))
        
        elif arr_from_resp[0] == 'XREAD' and arr_from_resp[1] == 'streams':
            queries = arr_from_resp[2:]
            query_keys = queries[:len(queries) // 2]
            query_ids = queries[len(queries) // 2:]
            key_id_hm = dict(zip(query_keys, query_ids))
            res_arr = []
            for stream_name, from_stream_key in key_id_hm.items():
                # need to get streams with higher ms and streams with same ms but higher id
                max_ms = radix_tree_hm[stream_name].max_ms
                start_seq = str(int(from_stream_key.split('-')[1]) + 1)
                temp_arr = radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, from_stream_key.split('-')[0], start_seq, '')
                for id in range(int(from_stream_key.split('-')[0]) + 1, max_ms + 1):
                    temp_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, str(id), '', '')
                res_arr += [
                    [stream_name, temp_arr]
                ]
            string_to_return = create_resp_str_from_arr(res_arr)
            connection.sendall(string_to_return.encode("utf-8"))
        
        elif arr_from_resp[0] == 'XREAD' and arr_from_resp[1] == 'block':
            curr_time = time.time_ns() // 1_000_000
            timeout = float(arr_from_resp[2])
            queries = arr_from_resp[4:]
            query_keys = queries[:len(queries) // 2]
            query_ids = queries[len(queries) // 2:]
            key_id_hm = dict(zip(query_keys, query_ids))
            for key, query_id in key_id_hm.items():
                if query_id == '$':
                    query_id = f'{radix_tree_hm[key].max_ms}-{radix_tree_hm[key].max_seq}'
                    key_id_hm[key] = query_id
            clients_waiting_xread.append([connection, key_id_hm, timeout, timeout + curr_time, False])

def get_res_arr_xread(radix_tree_hm, radix_tree_values_hm, key_id_hm):
    res_arr = []
    for stream_name, from_stream_key in key_id_hm.items():
        # need to get streams with higher ms and streams with same ms but higher id
        max_ms = radix_tree_hm[stream_name].max_ms
        start_seq = str(int(from_stream_key.split('-')[1]) + 1)
        temp_arr = radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, from_stream_key.split('-')[0], start_seq, '')
        for id in range(int(from_stream_key.split('-')[0]) + 1, max_ms + 1):
            temp_arr += radix_tree_hm[stream_name].get_dicts_in_range(radix_tree_values_hm, str(id), '', '')
        res_arr += [
            [stream_name, temp_arr]
        ]
        if temp_arr == []:
            return []
    return res_arr

def handle_server_queue_xread(radix_tree_hm, radix_tree_values_hm, clients_waiting_xread, run_once):
    # clients_waiting_xread - [[connection, key_id_hm, timeout, expiry_time, deleted],...]
    while True:
        # print(clients_waiting_xread)
        curr_time = time.time_ns() // 1_000_000
        for connection_info_idx in range(len(clients_waiting_xread)):
            connection_info = clients_waiting_xread[connection_info_idx]
            connection = connection_info[0]
            key_id_hm = connection_info[1]
            timeout = connection_info[2]
            expiry_time = connection_info[3]
            deleted = connection_info[4]
            if deleted:
                continue
            # print('kkl', key_id_hm)
            res_arr = get_res_arr_xread(radix_tree_hm, radix_tree_values_hm, key_id_hm)
            if len(res_arr) == 0 and expiry_time <= curr_time and timeout != 0:
                clients_waiting_xread[connection_info_idx][4] = True
                string_to_return = '*-1\r\n'
                connection.sendall(string_to_return.encode("utf-8"))
                continue
            if len(res_arr) > 0:
                clients_waiting_xread[connection_info_idx][4] = True
                string_to_return = create_resp_str_from_arr(res_arr)
                connection.sendall(string_to_return.encode("utf-8"))
        if run_once:
            break

def handle_server_queue_blpop(server_queue_hm, client_lists_hm, addr_connection_hm, run_once):
    while True:
        curr_time = time.time_ns() // 1_000_000
        if len(server_queue_hm) == 0:
            if run_once:
                break
            continue
        server_queue_hm_deepcopy = copy.deepcopy(server_queue_hm)
        keys, values = server_queue_hm_deepcopy.keys(), server_queue_hm_deepcopy.values()
        for list_key, deq in zip(keys, values):
            if len(client_lists_hm[list_key]) > 0:
                item = deq[0]
                connection = addr_connection_hm[item[0]]
                timeout = item[1]
                expiry = item[2]
                lazy_deleted = item[3]
                if lazy_deleted:
                    continue
                item[3] = True
                if timeout != 0 and expiry <= curr_time:
                    string_to_return = '*-1\r\n'
                    connection.sendall(string_to_return.encode("utf-8"))
                    continue
                popped_elem = client_lists_hm[list_key][0]
                client_lists_hm[list_key] = client_lists_hm[list_key][1:]
                arr = [list_key, popped_elem]
                string_to_return = create_resp_str_from_arr(arr) 
                connection.sendall(string_to_return.encode("utf-8"))
            else:
                for item in deq:
                    connection = addr_connection_hm[item[0]]
                    timeout = item[1]
                    expiry = item[2]
                    lazy_deleted = item[3]
                    if timeout != 0 and expiry <= curr_time and not lazy_deleted:
                        string_to_return = '*-1\r\n'
                        connection.sendall(string_to_return.encode("utf-8"))
                        item[3] = True
        server_queue_hm = server_queue_hm_deepcopy
        if run_once:
            break
            

def main():
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!")

    # Uncomment the code below to pass the first stage
    server_socket = socket.create_server(("localhost", 6379), reuse_port=True)
    addr_connection_hm = {}

    client_hm = {}

    # server_queue : list_key, deque
    server_queue_hm = defaultdict(deque)
    client_lists_hm = defaultdict(list)
    server_queue_thread = threading.Thread(target=handle_server_queue_blpop, args=(server_queue_hm, client_lists_hm, addr_connection_hm, False), daemon=True)
    server_queue_thread.start()

    # Streams
    radix_tree_hm = defaultdict(streams.RadixTree)
    radix_tree_values_hm = defaultdict(dict)
    clients_waiting_xread = []
    stream_xread_thread = threading.Thread(target=handle_server_queue_xread, args=(radix_tree_hm, radix_tree_values_hm, clients_waiting_xread, False), daemon=True)
    stream_xread_thread.start()

    while True:
        connection, addr = server_socket.accept() # wait for client
        addr_connection_hm[addr] = connection
        client_thread = threading.Thread(target=handle_client, args=(connection, addr, addr_connection_hm, server_queue_hm, client_lists_hm, radix_tree_hm, radix_tree_values_hm, client_hm, clients_waiting_xread), daemon=True)
        client_thread.start()

if __name__ == "__main__":
    main()
